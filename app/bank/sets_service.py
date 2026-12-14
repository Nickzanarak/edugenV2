"""คลังข้อสอบแบบใหม่ (รอบ ฉ · 01 §6.9–6.10 · 02 B1–B6)

users/{uid}/bankSets/{setId}                  ชุด: title questionCount nextOrder docCounts manualCount
users/{uid}/bankSets/{setId}/questions/{qId}  ข้อในชุด 1 ข้อ = 1 แฟ้ม

ต่างจากคลังเดิม (users/{uid}/bank/questions|quizzes แฟ้มเดียวทั้งรายการ · โค้ดลบแล้วรอบ 4ค ข้อมูลเดิมใน Firestore ยังอยู่):
- ข้ออยู่ใต้ชุด: ลบชุด = ลบข้อในชุด · "ลบออกจากชุด" = ลบข้อจริง · ไม่มีข้อลอย
- 1 ข้อ = 1 แฟ้ม: ไม่ชนเพดาน 1 MB ไม่เขียนทับกันเอง · id จาก Firestore ไม่ชนกัน
- ยังกันข้อซ้ำในชุดแบบเดิม (same_question ≥ NEAR_DUP_THRESHOLD · 01 §9 ข้อ 22) และเพิ่มข้อลงชุดได้เหมือนเดิม
- เก็บจากผลสอบ: ส่งแค่ {docId, qid} หลังบ้านก๊อปข้อจาก slots/quiz เอง (02 B5)
- ข้อจำที่มา {docId, fileName, qid, pages} · ลบเอกสารแล้วข้อในคลังไม่หาย ชื่อเอกสารยังแสดงได้

"""
from typing import Dict, List, Optional, Tuple

from app.db import documents as docs_db
from app.jobs import job_service
from app.quiz.nlp import same_question
from app.shared.config import settings

try:
    from google.cloud.firestore_v1.base_query import FieldFilter
except Exception:  # ไม่มีไลบรารี (เทสต์)
    FieldFilter = None

CHOICE_LETTERS = ["ก", "ข", "ค", "ง", "จ", "ฉ"]   # ย้ายมาจาก bank_service.py (ลบแล้วรอบ 4ค)
TITLE_MAX_CHARS = 200
DEFAULT_TITLE = "แบบทดสอบ"          # เท่าทางเดิม (สร้างชุดไม่ใส่ชื่อ)
QUESTION_MAX_CHARS = 5_000
CHOICE_MAX_CHARS = 1_000
EXPLAIN_MAX_CHARS = 5_000
MIN_CHOICES, MAX_CHOICES = 2, 6    # 02 §5.10 "ตัวเลือก 2–6" (ทางเดิมบังคับ 4–6)
PUBLIC_Q_FIELDS = ("type", "question", "choices", "answer", "explain", "order", "mode",
                   "createdAt", "updatedAt")


class BankError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# ---------------------------------------------------------------- ตัวช่วย

def _db():
    try:
        return docs_db._get_db()
    except docs_db.DbUnavailable:
        raise BankError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)


def _sets(db, uid: str):
    return db.collection("users").document(uid).collection("bankSets")


def _set_ref(db, uid: str, set_id: str):
    return _sets(db, uid).document(set_id)


def _not_set() -> BankError:
    return BankError("set_not_found", "ไม่พบชุดข้อสอบ", 404)


def _set_out(set_id: str, data: Dict) -> Dict:
    counts = data.get("docCounts") or {}
    return {
        "setId": set_id,
        "title": data.get("title") or "",
        "questionCount": data.get("questionCount") or 0,
        "docCount": sum(1 for n in counts.values() if n > 0),      # "จาก N เอกสาร"
        "manualCount": data.get("manualCount") or 0,                 # "เพิ่มเอง M ข้อ"
        "createdAt": data.get("createdAt"),
        "updatedAt": data.get("updatedAt"),
    }


def _q_out(q_id: str, data: Dict, deleted_docs: Optional[set] = None) -> Dict:
    out = {"qId": q_id, **{k: data.get(k) for k in PUBLIC_Q_FIELDS}}
    src = data.get("source")
    out["source"] = {"docId": src.get("docId"), "fileName": src.get("fileName")} if src else None
    out["sourceDeleted"] = bool(src and deleted_docs is not None and src.get("docId") in deleted_docs)
    return out


def _clean_title(title, *, default: Optional[str] = None) -> str:
    if title is None or (isinstance(title, str) and not title.strip()):
        if default is not None:
            return default
        raise BankError("title_empty", "ต้องมีชื่อชุด", 400)
    if not isinstance(title, str):
        raise BankError("bad_request", "ชื่อชุดต้องเป็นข้อความ", 400)
    title = title.strip()
    if len(title) > TITLE_MAX_CHARS:
        raise BankError("title_too_long", f"ชื่อชุดยาวเกิน {TITLE_MAX_CHARS} ตัวอักษร", 400)
    return title


def _bad(message: str) -> BankError:
    return BankError("bad_question", message, 400)


def clean_question(body: Dict) -> Dict:
    """ข้อที่ผู้ใช้กรอกเอง (เพิ่ม / แก้) → ช่องที่เก็บ · ผิดรูป = bad_question 400 (02 B4)
    ปรนัย: ตัวเลือก 2–6 ที่ไม่ว่าง เฉลยเป็นตัวอักษรของตัวเลือกที่มีจริง
    ถูก/ผิด: เฉลย true/false (รับ จริง/เท็จ ด้วยแบบทางเดิม)"""
    if not isinstance(body, dict):
        raise BankError("bad_request", "ต้องส่งข้อมูลข้อสอบเป็น JSON object", 400)
    qtype = str(body.get("type") or "").strip().lower()
    if qtype not in ("mcq", "tf"):
        raise _bad("ชนิดข้อสอบต้องเป็น mcq หรือ tf")
    question = body.get("question")
    if not isinstance(question, str) or not question.strip():
        raise _bad("ต้องมีโจทย์")
    if len(question) > QUESTION_MAX_CHARS:
        raise _bad(f"โจทย์ยาวเกิน {QUESTION_MAX_CHARS:,} ตัวอักษร")
    explain = body.get("explain") or ""
    if not isinstance(explain, str) or len(explain) > EXPLAIN_MAX_CHARS:
        raise _bad("คำอธิบายต้องเป็นข้อความไม่เกิน 5,000 ตัวอักษร")
    answer = body.get("answer")
    answer = answer.strip() if isinstance(answer, str) else ""

    if qtype == "mcq":
        raw = body.get("choices")
        if not isinstance(raw, list) or not all(isinstance(c, str) for c in raw):
            raise _bad("ตัวเลือกต้องเป็นรายการข้อความ")
        choices = [c.strip() for c in raw if c.strip()]
        if not MIN_CHOICES <= len(choices) <= MAX_CHOICES:
            raise _bad(f"ตัวเลือกต้องมี {MIN_CHOICES}–{MAX_CHOICES} ข้อ (กรอกมา {len(choices)} ข้อ)")
        if any(len(c) > CHOICE_MAX_CHARS for c in choices):
            raise _bad(f"ตัวเลือกยาวเกิน {CHOICE_MAX_CHARS:,} ตัวอักษร")
        valid = CHOICE_LETTERS[:len(choices)]
        if answer not in valid:
            raise _bad(f"เฉลยต้องเป็น {'/'.join(valid)}")
    else:
        choices = None
        low = answer.lower()
        if low not in ("true", "false", "จริง", "เท็จ"):
            raise _bad("เฉลยข้อถูก/ผิดต้องเป็น true หรือ false")
        answer = "true" if low in ("true", "จริง") else "false"

    return {"type": qtype, "question": question.strip(), "choices": choices, "answer": answer,
            "explain": explain.strip(), "topic": ""}


def _from_quiz(db, uid: str, doc_id, qid) -> Dict:
    """ก๊อปข้อจากข้อสอบของเอกสาร (slots/quiz · เก็บหลังสลับตัวเลือกแล้ว = ตรงกับที่จอแสดง)"""
    if not isinstance(doc_id, str) or not isinstance(qid, str) or not doc_id or not qid:
        raise BankError("bad_request", "ต้องมี docId และ qid เป็นข้อความ", 400)
    cover_ref = docs_db._doc_ref(db, uid, doc_id)
    cover = cover_ref.get()
    if not cover.exists:
        raise BankError("not_found", "ไม่พบเอกสาร", 404)
    slot = cover_ref.collection("slots").document("quiz").get()
    questions = (slot.to_dict() or {}).get("questions") or [] if slot.exists else []
    q = next((x for x in questions if x.get("qid") == qid), None)
    if q is None:
        raise BankError("question_not_found", "ไม่พบข้อนี้ในข้อสอบของเอกสาร", 404)
    return {
        "type": q.get("type"),
        "question": q.get("question") or "",
        "choices": list(q["choices"]) if q.get("choices") else None,
        "answer": q.get("answer"),
        "explain": q.get("explain") or "",
        "topic": "",
        "mode": q.get("mode"),
        "base": q.get("base"),
        "source": {"docId": doc_id, "fileName": (cover.to_dict() or {}).get("fileName") or "",
                   "qid": qid, "pages": q.get("sourcePages") or ""},
    }


def _same_source(a: Optional[Dict], b: Optional[Dict]) -> bool:
    return bool(a and b and a.get("docId") == b.get("docId") and a.get("qid") == b.get("qid"))


def _is_duplicate(new: Dict, existing: List[Dict]) -> bool:
    """กันข้อซ้ำในชุดแบบเดิม (เทียบโจทย์ด้วย same_question) + ข้อเดียวกันจากข้อสอบเดียวกัน"""
    text = (new.get("question") or "").strip()
    for old in existing:
        if _same_source(new.get("source"), old.get("source")):
            return True
        old_text = (old.get("question") or "").strip()
        if text and old_text and same_question(text, old_text, settings.NEAR_DUP_THRESHOLD):
            return True
    return False


def _count_patch(data: Dict, source: Optional[Dict], delta: int) -> Dict:
    """ตัวนับบนชุดเมื่อเพิ่ม (+1) / ลบ (-1) ข้อ: questionCount · docCounts · manualCount"""
    patch = {"questionCount": max(0, (data.get("questionCount") or 0) + delta)}
    if source and source.get("docId"):
        counts = dict(data.get("docCounts") or {})
        n = max(0, counts.get(source["docId"], 0) + delta)
        if n:
            counts[source["docId"]] = n
        else:
            counts.pop(source["docId"], None)
        patch["docCounts"] = counts
    else:
        patch["manualCount"] = max(0, (data.get("manualCount") or 0) + delta)
    return patch


def _wrap(fn, what: str):
    """ทำ fn · BankError ส่งต่อ · error อื่น = save_failed 500 + log"""
    try:
        return fn()
    except BankError:
        raise
    except Exception as e:
        print(f"[BANK] {what} ไม่สำเร็จ: {type(e).__name__}: {e}", flush=True)
        raise BankError("save_failed", f"{what}ไม่สำเร็จ", 500)


# ---------------------------------------------------------------- ชุด (B1 B2)

def _set_has(db, set_ref, doc_id: str, qid: str) -> bool:
    q = set_ref.collection("questions")
    if FieldFilter is not None:
        q = q.where(filter=FieldFilter("source.qid", "==", qid))
    else:
        q = q.where("source.qid", "==", qid)
    return any((s.to_dict().get("source") or {}).get("docId") == doc_id for s in q.stream())


def list_sets(uid: str, doc_id: Optional[str] = None, qid: Optional[str] = None) -> Dict:
    """ชุดทั้งหมด เรียงตามเวลาสร้าง (เหมือนทางเดิม) · อ่านพัง = list_failed (กฎ 20 ไม่คืนว่าง)
    ใส่ ?docId=&qid= มา = แต่ละชุดบอก hasQuestion ว่ามีข้อนี้แล้วไหม (ป๊อปอัป "เก็บข้อนี้ลงชุดไหน" 02 §5.7)"""
    db = _db()
    try:
        snaps = list(_sets(db, uid).order_by("createdAt").stream())
        items = [_set_out(s.id, s.to_dict()) for s in snaps]
        if doc_id and qid:
            for item, snap in zip(items, snaps):
                item["hasQuestion"] = _set_has(db, snap.reference, doc_id, qid)
    except Exception as e:
        print(f"[BANK] อ่านรายการชุดไม่สำเร็จ: {type(e).__name__}: {e}", flush=True)
        raise BankError("list_failed", "โหลดคลังข้อสอบไม่สำเร็จ", 500)
    return {"items": items}


def create_set(uid: str, title) -> Dict:
    title = _clean_title(title, default=DEFAULT_TITLE)
    db = _db()
    ref = _sets(db, uid).document()
    now = docs_db._now()

    def go():
        ref.set({"title": title, "questionCount": 0, "nextOrder": 1, "docCounts": {},
                 "manualCount": 0, "createdAt": now, "updatedAt": now, "legacyId": None})
        return _set_out(ref.id, ref.get().to_dict())
    return _wrap(go, "สร้างชุด")


def rename_set(uid: str, set_id: str, title) -> Dict:
    title = _clean_title(title)
    db = _db()
    ref = _set_ref(db, uid, set_id)

    def body(tx):
        if not ref.get(transaction=tx).exists:
            raise _not_set()
        tx.update(ref, {"title": title, "updatedAt": docs_db._now()})

    def go():
        job_service._in_transaction(db, body)
        return _set_out(set_id, ref.get().to_dict())
    return _wrap(go, "เปลี่ยนชื่อชุด")


def delete_set(uid: str, set_id: str) -> Dict:
    """ลบชุด = ลบข้อในชุดด้วย (01 §6.10 · คำเตือนในหน้าเว็บต้องบอก B3)"""
    db = _db()
    ref = _set_ref(db, uid, set_id)

    def go():
        if not ref.get().exists:
            raise _not_set()
        n = db.recursive_delete(ref)
        print(f"[BANK] ลบชุด {set_id} ({n} แฟ้ม)", flush=True)
        return {"ok": True, "setId": set_id}
    return _wrap(go, "ลบชุด")


# ---------------------------------------------------------------- ข้อในชุด (B3 B4 B5)

def _read_set_questions(db, set_ref) -> List[Tuple[str, Dict]]:
    return [(s.id, s.to_dict()) for s in set_ref.collection("questions").order_by("order").stream()]


def list_questions(uid: str, set_id: str) -> Dict:
    """ข้อเรียงตาม order + ที่มา + sourceDeleted (อ่านปกแฟ้มเท่าจำนวนเอกสารที่ไม่ซ้ำ)"""
    db = _db()
    ref = _set_ref(db, uid, set_id)
    try:
        snap = ref.get()
        if not snap.exists:
            raise _not_set()
        rows = _read_set_questions(db, ref)
        doc_ids = {(d.get("source") or {}).get("docId") for _, d in rows} - {None, ""}
        deleted = {i for i in doc_ids if docs_db._doc_ref(db, uid, i).get().exists is False}
    except BankError:
        raise
    except Exception as e:
        print(f"[BANK] อ่านข้อในชุดไม่สำเร็จ {set_id}: {type(e).__name__}: {e}", flush=True)
        raise BankError("list_failed", "โหลดชุดข้อสอบไม่สำเร็จ", 500)
    return {"set": _set_out(set_id, snap.to_dict()),
            "items": [_q_out(i, d, deleted) for i, d in rows]}


def add_question(uid: str, set_id: str, body) -> Dict:
    """เพิ่มข้อลงชุด 2 แบบ:
    - เก็บจากผลสอบ {docId, qid} → ก๊อปจาก slots/quiz (B5)
    - เพิ่มเอง {type, question, choices, answer, explain} (B4)
    ซ้ำกับข้อในชุด = duplicate 409 (ไม่เขียนอะไร) · เขียนข้อ + ตัวนับบนชุดใน transaction เดียว"""
    if not isinstance(body, dict):
        raise BankError("bad_request", "ต้องส่งข้อมูลเป็น JSON object", 400)
    db = _db()
    set_ref = _set_ref(db, uid, set_id)
    if not _wrap(lambda: set_ref.get().exists, "อ่านชุด"):
        raise _not_set()
    if "qid" in body or "docId" in body:
        new = _wrap(lambda: _from_quiz(db, uid, body.get("docId"), body.get("qid")), "อ่านข้อสอบ")
    else:
        new = {**clean_question(body), "mode": None, "base": None, "source": None}

    existing = [d for _, d in _wrap(lambda: _read_set_questions(db, set_ref), "อ่านข้อในชุด")]
    if _is_duplicate(new, existing):
        raise BankError("duplicate", "ข้อนี้มีอยู่ในชุดนี้แล้ว", 409)

    q_ref = set_ref.collection("questions").document()

    def body_tx(tx):
        snap = set_ref.get(transaction=tx)
        if not snap.exists:
            raise _not_set()
        data = snap.to_dict()
        now = docs_db._now()
        order = data.get("nextOrder") or (data.get("questionCount") or 0) + 1
        tx.set(q_ref, {**new, "order": order, "createdAt": now, "updatedAt": now, "legacyId": None})
        tx.update(set_ref, {**_count_patch(data, new.get("source"), +1),
                            "nextOrder": order + 1, "updatedAt": now})

    def go():
        job_service._in_transaction(db, body_tx)
        return _q_out(q_ref.id, q_ref.get().to_dict(), set())
    return _wrap(go, "บันทึกข้อลงชุด")


def update_question(uid: str, set_id: str, q_id: str, body) -> Dict:
    """แก้โจทย์ / ตัวเลือก / เฉลย / คำอธิบาย (B6) · ที่มา โหมด ลำดับ คงเดิม"""
    fields = clean_question(body)
    db = _db()
    set_ref = _set_ref(db, uid, set_id)
    q_ref = set_ref.collection("questions").document(q_id)

    def body_tx(tx):
        s = set_ref.get(transaction=tx)
        q = q_ref.get(transaction=tx)
        if not s.exists:
            raise _not_set()
        if not q.exists:
            raise BankError("question_not_found", "ไม่พบข้อนี้ในชุด", 404)
        now = docs_db._now()
        tx.update(q_ref, {**fields, "updatedAt": now})
        tx.update(set_ref, {"updatedAt": now})

    def go():
        job_service._in_transaction(db, body_tx)
        return _q_out(q_id, q_ref.get().to_dict(), set())
    return _wrap(go, "แก้ข้อ")


def delete_question(uid: str, set_id: str, q_id: str) -> Dict:
    """ลบข้อจริง (ข้ออยู่ใต้ชุด ไม่มีข้อลอย) + ตัวนับบนชุด ใน transaction เดียว"""
    db = _db()
    set_ref = _set_ref(db, uid, set_id)
    q_ref = set_ref.collection("questions").document(q_id)

    def body_tx(tx):
        s = set_ref.get(transaction=tx)
        q = q_ref.get(transaction=tx)
        if not s.exists:
            raise _not_set()
        if not q.exists:
            raise BankError("question_not_found", "ไม่พบข้อนี้ในชุด", 404)
        tx.delete(q_ref)
        tx.update(set_ref, {**_count_patch(s.to_dict(), q.to_dict().get("source"), -1),
                            "updatedAt": docs_db._now()})

    _wrap(lambda: job_service._in_transaction(db, body_tx), "ลบข้อ")
    return {"ok": True, "qId": q_id}


def export_bundle(uid: str, set_id: str) -> Tuple[str, List[Dict]]:
    """ชื่อชุด + ข้อเรียงตาม order สำหรับส่งออก PDF (B6) · ชุดว่าง = set_empty"""
    db = _db()
    ref = _set_ref(db, uid, set_id)
    try:
        snap = ref.get()
        if not snap.exists:
            raise _not_set()
        rows = _read_set_questions(db, ref)
    except BankError:
        raise
    except Exception as e:
        print(f"[BANK] อ่านชุดเพื่อส่งออกไม่สำเร็จ {set_id}: {type(e).__name__}: {e}", flush=True)
        raise BankError("list_failed", "โหลดชุดข้อสอบไม่สำเร็จ", 500)
    if not rows:
        raise BankError("set_empty", "ชุดนี้ยังไม่มีข้อสอบ", 400)
    return snap.to_dict().get("title") or DEFAULT_TITLE, [d for _, d in rows]
