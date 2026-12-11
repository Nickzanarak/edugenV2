"""Firestore ปลอมในหน่วยความจำ สำหรับเทสต์ชั้น DB แบบใหม่ (ไม่ต่อเน็ต ไม่เสียเงิน)

ทำเท่าที่โค้ดใช้: collection / document / set / get / update / delete / stream / batch / transaction
และเลียนเพดานจริง 2 ข้อ ให้เทสต์จับได้ถ้าโค้ดเขียนเกิน:
- 1 แฟ้มไม่เกิน 1 MiB (1,048,576 ไบต์)
- 1 batch ไม่เกิน 10 MiB และไม่เกิน 500 คำสั่ง

รอบ ฉ เพิ่ม: Query.select / start_after / where · recursive_delete · DocRef.collections ·
CollRef.list_documents (สคริปต์ล้างข้อมูลใช้)

transaction (รอบ ค): ใช้คู่กับ fake_transactional แทน firestore.transactional
- ทำทีละ transaction (ล็อกทั้งฐาน) เหมือนของจริงที่กันงานชนกัน
- ต้องอ่านก่อนเขียน (ของจริงห้ามอ่านหลังเขียนใน transaction เดียวกัน)
- ฟังก์ชันข้างในพัง = ไม่เขียนอะไรเลย
"""
import datetime
import threading
import uuid

try:
    from google.cloud.firestore import SERVER_TIMESTAMP
except Exception:  # ไม่มีไลบรารี
    SERVER_TIMESTAMP = object()

DOC_LIMIT = 1_048_576
BATCH_LIMIT = 10 * 1_048_576
BATCH_MAX_OPS = 500


class FakeLimitError(Exception):
    pass


def estimate_size(value) -> int:
    """ขนาดโดยประมาณแบบ Firestore (string = ไบต์ UTF-8 + 1 · ตัวเลข 8 · map/list รวมลูก)"""
    if value is None or isinstance(value, bool):
        return 1
    if isinstance(value, (int, float)):
        return 8
    if isinstance(value, str):
        return len(value.encode("utf-8")) + 1
    if isinstance(value, (bytes, bytearray)):
        return len(value)
    if isinstance(value, dict):
        return sum(len(k.encode("utf-8")) + 1 + estimate_size(v) for k, v in value.items()) + 32
    if isinstance(value, (list, tuple)):
        return sum(estimate_size(v) for v in value)
    return 8  # timestamp / sentinel


_last_server_time = [datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)]


def _server_now():
    """เวลาเซิร์ฟเวอร์ปลอม: เดินหน้าเสมอ (นาฬิกา Windows ละเอียดไม่พอ เขียนติดกันได้เวลาเท่ากัน
    ของจริงเขียนทีละครั้งได้เวลาต่างกัน · รอบ จ เรียงถาม-ตอบตามเวลา)"""
    now = datetime.datetime.now(datetime.timezone.utc)
    if now <= _last_server_time[0]:
        now = _last_server_time[0] + datetime.timedelta(microseconds=1)
    _last_server_time[0] = now
    return now


def _resolve(value):
    """SERVER_TIMESTAMP → เวลาจริง (แบบที่ Firestore ทำตอนเขียน)"""
    if value is SERVER_TIMESTAMP:
        return _server_now()
    if isinstance(value, dict):
        return {k: _resolve(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve(v) for v in value]
    return value


class Snapshot:
    def __init__(self, ref, data):
        self.reference = ref
        self.id = ref.id
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class DocRef:
    def __init__(self, store, path):
        self._store = store
        self.path = path
        self.id = path[-1]

    def collection(self, name):
        return CollRef(self._store, self.path + (name,))

    def _check(self, data):
        size = estimate_size(data)
        if size > DOC_LIMIT:
            raise FakeLimitError(f"แฟ้ม {'/'.join(self.path)} ใหญ่ {size:,} ไบต์ เกิน 1 MiB")

    def set(self, data, merge=False):
        data = _resolve(data)
        new = {**(self._store.docs.get(self.path) or {}), **data} if merge else dict(data)
        self._check(new)
        self._store.docs[self.path] = new

    def update(self, data):
        if self.path not in self._store.docs:
            raise KeyError(f"ไม่มีแฟ้ม {'/'.join(self.path)}")
        new = {**self._store.docs[self.path], **_resolve(data)}
        self._check(new)
        self._store.docs[self.path] = new

    def get(self, transaction=None):
        if transaction is not None and transaction._ops:
            raise FakeLimitError("อ่านหลังเขียนใน transaction เดียวกัน (ของจริงไม่ยอม)")
        return Snapshot(self, self._store.docs.get(self.path))

    def delete(self):
        self._store.docs.pop(self.path, None)

    def collections(self):
        """กล่องย่อยที่มีแฟ้มอยู่ข้างใต้ (แบบของจริง: กล่องว่างไม่นับ)"""
        n = len(self.path)
        names = sorted({p[n] for p in self._store.docs if len(p) > n + 1 and p[:n] == self.path})
        return [CollRef(self._store, self.path + (name,)) for name in names]


class CollRef:
    def __init__(self, store, path):
        self._store = store
        self.path = path
        self.id = path[-1]

    def document(self, doc_id=None):
        return DocRef(self._store, self.path + (doc_id or uuid.uuid4().hex[:20],))

    def stream(self):
        n = len(self.path) + 1
        for p in sorted(self._store.docs):
            if len(p) == n and p[:-1] == self.path:
                yield Snapshot(DocRef(self._store, p), self._store.docs[p])

    def get(self):
        return list(self.stream())

    def list_documents(self):
        """ทุก id ในกล่องนี้ รวมแฟ้มที่ไม่มีตัวแต่มีของข้างใต้ (แบบของจริง)"""
        n = len(self.path)
        ids = sorted({p[n] for p in self._store.docs if len(p) > n and p[:n] == self.path})
        return [DocRef(self._store, self.path + (i,)) for i in ids]

    def order_by(self, field, direction="ASCENDING"):
        return Query(self, [(field, direction)])

    def limit(self, n):
        return Query(self, [], n)

    def where(self, field=None, op=None, value=None, *, filter=None):
        return Query(self, []).where(field, op, value, filter=filter)

    def select(self, fields):
        return Query(self, []).select(fields)


def _field(data, path):
    """อ่านช่องแบบมีจุด เช่น "source.qid" · ไม่มี = _MISSING"""
    cur = data
    for k in path.split("."):
        if not isinstance(cur, dict) or k not in cur:
            return _MISSING
        cur = cur[k]
    return cur


_MISSING = object()


class Query:
    """order_by / limit (รอบ จ) · select / start_after / where "==" (รอบ ฉ)
    แฟ้มที่ไม่มีช่องที่ใช้เรียงถูกตัดออก เหมือนของจริง (กฎ 16)
    start_after(snapshot): ต่อจากแฟ้มนั้นตามลำดับที่เรียง (ค่าเท่ากันเรียงตาม id เหมือนของจริง)"""

    def __init__(self, coll, order, limit=None, fields=None, after=None, wheres=()):
        self._coll = coll
        self._order = order
        self._limit = limit
        self._fields = fields
        self._after = after
        self._wheres = tuple(wheres)

    def _copy(self, **kw):
        args = dict(order=self._order, limit=self._limit, fields=self._fields,
                    after=self._after, wheres=self._wheres)
        args.update(kw)
        return Query(self._coll, **args)

    def order_by(self, field, direction="ASCENDING"):
        return self._copy(order=self._order + [(field, direction)])

    def limit(self, n):
        return self._copy(limit=n)

    def select(self, fields):
        return self._copy(fields=list(fields))

    def start_after(self, snapshot):
        return self._copy(after=snapshot)

    def where(self, field=None, op=None, value=None, *, filter=None):
        if filter is not None:   # FieldFilter(field, op, value)
            field, op, value = filter.field_path, filter.op_string, filter.value
        if op != "==":
            raise NotImplementedError("Firestore ปลอมรองรับแค่ ==")
        return self._copy(wheres=self._wheres + ((field, value),))

    def stream(self):
        store, path = self._coll._store, self._coll.path
        n = len(path) + 1
        snaps = [Snapshot(DocRef(store, p), d) for p, d in list(store.docs.items())
                 if len(p) == n and p[:-1] == path]
        for field, value in self._wheres:
            snaps = [s for s in snaps if _field(s._data, field) == value]
        snaps.sort(key=lambda s: s.id)
        for field, direction in reversed(self._order):
            snaps = [s for s in snaps if field in s._data]
            snaps.sort(key=lambda s: s._data[field], reverse=(direction == "DESCENDING"))
        if self._after is not None:
            ids = [s.id for s in snaps]
            if self._after.id in ids:
                snaps = snaps[ids.index(self._after.id) + 1:]
            else:
                raise ValueError("start_after: แฟ้มไม่อยู่ในผล (Firestore ปลอม)")
        if self._limit is not None:
            snaps = snaps[:self._limit]
        if self._fields is not None:
            snaps = [Snapshot(s.reference, {k: v for k, v in s._data.items() if k in self._fields})
                     for s in snaps]
        yield from snaps

    def get(self):
        return list(self.stream())


class Batch:
    def __init__(self, store):
        self._store = store
        self._ops = []

    def set(self, ref, data, merge=False):
        self._ops.append(("set", ref, data, merge))

    def update(self, ref, data):
        self._ops.append(("update", ref, data, False))

    def delete(self, ref):
        self._ops.append(("delete", ref, None, False))

    def commit(self):
        if self._store.fail_next_commits > 0:
            self._store.fail_next_commits -= 1
            raise RuntimeError("Firestore ปลอม: commit พัง (จำลอง)")
        if len(self._ops) > BATCH_MAX_OPS:
            raise FakeLimitError(f"batch มี {len(self._ops)} คำสั่ง เกิน {BATCH_MAX_OPS}")
        total = sum(estimate_size(d) for _, _, d, _ in self._ops if d is not None)
        if total > BATCH_LIMIT:
            raise FakeLimitError(f"batch ใหญ่ {total:,} ไบต์ เกิน 10 MiB")
        for op, ref, data, merge in self._ops:
            if op == "set":
                ref._check(data)
        # ผ่านทุกด่านแล้วค่อยเขียน (ทั้ง batch สำเร็จหรือพังพร้อมกัน เหมือนของจริง)
        for op, ref, data, merge in self._ops:
            if op == "set":
                ref.set(data, merge=merge)
            elif op == "update":
                ref.update(data)
            else:
                ref.delete()
        self._store.commits.append(len(self._ops))
        self._ops = []


class Transaction(Batch):
    """transaction ปลอม: เก็บคำสั่งเขียนไว้ แล้วลงทีเดียวตอนจบ (ตรวจเพดานเหมือน batch)"""


def fake_transactional(fn):
    """แทน firestore.transactional: ล็อกทั้งฐาน → รันฟังก์ชัน → เขียนทีเดียว · พังกลางทาง = ไม่เขียน"""
    def wrapper(transaction, *args, **kwargs):
        with transaction._store.lock:
            result = fn(transaction, *args, **kwargs)
            transaction.commit()
            return result
    return wrapper


class FakeFirestore:
    def __init__(self):
        self.docs = {}              # path tuple → dict
        self.commits = []           # จำนวนคำสั่งของแต่ละ batch ที่ commit สำเร็จ
        self.fail_next_commits = 0  # ตั้ง > 0 ให้ commit ครั้งถัดไปพัง
        self.lock = threading.RLock()

    def collection(self, name):
        return CollRef(self, (name,))

    def batch(self):
        return Batch(self)

    def transaction(self):
        return Transaction(self)

    def recursive_delete(self, reference, bulk_writer=None, chunk_size=5000):
        """ลบแฟ้ม + ทุกอย่างข้างใต้ (ของจริง: Client.recursive_delete) คืนจำนวนที่ลบ"""
        if self.fail_next_commits > 0:
            self.fail_next_commits -= 1
            raise RuntimeError("Firestore ปลอม: ลบพัง (จำลอง)")
        prefix = tuple(reference.path)
        gone = [p for p in self.docs if p[:len(prefix)] == prefix]
        for p in gone:
            del self.docs[p]
        return len(gone)

    def paths(self, prefix=()):
        return sorted(p for p in self.docs if p[:len(prefix)] == tuple(prefix))
