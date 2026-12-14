"""ถาม-ตอบแบบใหม่ที่จำบริบท (รอบ จ · ไฟล์ไอเดีย 05 · 01-db-design §6.8)

เมื่อผู้ใช้กดถาม (คำขอเดียว ไม่ใช่งานเบื้องหลัง · ไม่สำเร็จ = ไม่บันทึก):
1. อ่านบทสนทนา 5 รอบล่าสุดจาก qa (หน้าเว็บไม่ต้องส่งมา)
2. เติมคำถาม (P1) ถ้าไม่ใช่คำถามแรก · พัง = ใช้คำถามที่พิมพ์มา
3. เลือกเรื่องไม่เกิน 3 (P0 prompt เดิม) จากสารบัญเรื่องละ 400 ตัวอักษร · เอกสารทางสำรองเลือก 1 ก้อน
4. ตอบ (P2) จากเนื้อหาเต็มของเรื่องที่เลือก + บทสนทนา
5. เช็กว่าตอบครบไหม (P3) · ขาด → เลือกจากเรื่องที่ยังไม่ใช้ แล้วให้ AI เขียนคำตอบรวม (P4) · เก็บตกแค่ 1 รอบ
6. ตอบ "ไม่พบ" → ไม่มีเลขหน้า
7. บันทึก 1 แฟ้มใน qa + ปกแฟ้ม (updatedAt / status / qaCount) ใน transaction เดียว

ยืมตัวแยกบรรทัดหน้าอ้างอิงและตัวจัดรูปเลขหน้าจาก qa_service.py (ทางเดิม /qa ลบแล้วรอบ 4ค)
"""
import dataclasses
import re
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

from app.chunking import topic_chunker as tc
from app.chunking.chunking import build_chunk_index, chunk_page_range
from app.db import documents as docs_db
from app.jobs import job_service as js
from app.qa import doc_prompts as P
from app.qa.qa_service import _PAGE_NUM_RE, QAService
from app.shared import ai_service
from app.shared.config import settings
from app.shared.text import safe_json_loads

NOT_FOUND = "ไม่พบในเนื้อหาที่ให้มา"
HISTORY_TURNS = 5           # จำย้อนหลังกี่รอบ (เจ้าของเลือก)
QUESTION_MAX_CHARS = 2_000  # คำถามยาวเกินนี้ไม่รับ
REWRITE_MAX_CHARS = 1_000   # คำถามที่ AI เติมยาวเกินนี้ = ผิดปกติ ใช้คำถามที่พิมพ์แทน
MISSING_MAX = 5             # ประเด็นที่ขาดที่ส่งไปเก็บตกได้สูงสุด

# เวลา: ถาม-ตอบเป็นคำขอเดียว ต้องจบก่อน Azure ตัดที่ 230 วินาที
REQUEST_BUDGET = 200        # วินาทีทั้งคำถาม
ANSWER_TIMEOUT = 90         # ขั้นตอบ / เก็บตก (เท่า AI_TIMEOUT เดิม)
SMALL_TIMEOUT = 30          # ขั้นเติมคำถาม / เลือกเรื่อง / เช็ก (คำตอบสั้น)
FILL_MIN_LEFT = 60          # เหลือเวลาน้อยกว่านี้ ข้ามรอบเก็บตก
MIN_CALL_LEFT = 5           # เหลือน้อยกว่านี้ไม่เริ่มเรียก AI ครั้งใหม่


class QAError(Exception):
    """ถาม-ตอบไม่สำเร็จ · code ให้หน้าเว็บแปลงเป็นข้อความ (ไม่บันทึกอะไร)"""

    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class _AIFailed(Exception):
    pass


@dataclass
class Topic:
    no: int          # ลำดับเรื่องในเอกสาร (เริ่ม 1) = เลขในสารบัญ
    chunk_no: int    # อยู่ในกล่องก้อนไหน
    start: int       # หน้าแรกของเรื่อง (ข้อความพิมพ์เอง = หน้าจำลอง)
    end: int
    text: str        # เนื้อหาเต็มของเรื่อง ตัดจากเนื้อหาก้อนตรงทุกตัวอักษร


# ---------------------------------------------------------------- สารบัญเรื่อง

def _box_pages(box: Dict, source_type: str) -> List[tc.Page]:
    """หน้าของกล่องก้อน · PDF อ่านป้าย [หน้า N] · ข้อความพิมพ์เองแบ่งหน้าจำลองใหม่ในกล่อง
    (กล่องเริ่มที่ต้นหน้าจำลองเสมอ แบ่งแบบเดียวกันจึงได้หน้าเดิม แค่เลขหน้าต้องเลื่อนตามหน้าแรกของกล่อง)
    """
    text = box.get("text") or ""
    if source_type == "pdf":
        return tc.pages_from_labeled(text)
    offset = int(box.get("start") or 1) - 1
    return [dataclasses.replace(p, no=p.no + offset) for p in tc.pages_from_typed(text)]


def build_topics(boxes: List[Dict], source_type: str) -> List[Topic]:
    """เรื่องทุกเรื่องของเอกสาร เรียงตามหน้า · ใช้ `groups` ของแต่ละกล่อง (เรื่องที่ตัวกันพังผ่า = 2 เรื่อง)"""
    topics: List[Topic] = []
    for box in boxes:
        text = box.get("text") or ""
        pages = _box_pages(box, source_type)
        groups = box.get("groups") or [{"start": box.get("start"), "end": box.get("end")}]
        for g in groups:
            ps = [p for p in pages if g["start"] <= p.no <= g["end"]]
            if not ps:
                continue
            topics.append(Topic(no=len(topics) + 1, chunk_no=box.get("no"), start=g["start"],
                                end=g["end"], text=text[ps[0].start:ps[-1].end]))
    return topics


# ---------------------------------------------------------------- อ่านเลขที่ AI เลือก

_BRACKETED = re.compile(r"[\(\[【][^\)\]】]*[\)\]】]")
_PAGE_REF = re.compile(r"หน้า\s*\d+(?:\s*[-–]\s*\d+)?")


def parse_picks(raw: str, total: int, cap: int) -> List[int]:
    """เลขรายการที่ AI เลือก · ตัดวงเล็บและ "หน้า N" ทิ้งก่อน (แก้บั๊กเดิมที่อ่านเลขหน้าเป็นเลขก้อน)
    ไม่ซ้ำ เฉพาะ 1..total ไม่เกิน cap ตัว · ไม่ได้สักตัว = []
    """
    cleaned = _PAGE_REF.sub(" ", _BRACKETED.sub(" ", raw or ""))
    out: List[int] = []
    for n in (int(x) for x in re.findall(r"\d+", cleaned)):
        if 1 <= n <= total and n not in out:
            out.append(n)
    return out[:cap]


def is_not_found(answer: str) -> bool:
    """คำตอบขึ้นต้นด้วย "ไม่พบในเนื้อหาที่ให้มา" = ตอบไม่พบ (ตอบบางส่วนแล้วไม่พบบางประเด็น ไม่นับ)"""
    return (answer or "").strip().startswith(NOT_FOUND)


# ---------------------------------------------------------------- เรียก AI

def _complete(prompt: str, label: str, *, json_mode: bool = False, timeout: float = ANSWER_TIMEOUT,
              temperature: float = 0) -> str:
    """เรียก AI 1 ครั้ง (ไลบรารีไม่ลองซ้ำเอง) แล้วพิมพ์เวลา + โทเคนลง log"""
    t0 = time.perf_counter()
    kw = {"response_format": {"type": "json_object"}} if json_mode else {}
    r = ai_service.create_once(timeout=timeout, model=settings.AI_MODEL,
                               messages=[{"role": "user", "content": prompt}],
                               temperature=temperature, **kw)
    u = getattr(r, "usage", None)
    tokens = f"เข้า {u.prompt_tokens} ออก {u.completion_tokens}" if u else ""
    print(f"[TIME] {label:<22} {time.perf_counter() - t0:7.2f}s | {tokens}", flush=True)
    return (r.choices[0].message.content or "").strip()


class _Clock:
    """นับเวลาที่เหลือของคำขอนี้ · เวลารอ AI แต่ละครั้งไม่เกินที่เหลือ"""

    def __init__(self):
        self.t0 = time.monotonic()

    def left(self) -> float:
        return REQUEST_BUDGET - (time.monotonic() - self.t0)


def _call(prompt: str, label: str, clock: _Clock, cap: float, *, attempts: int = 1,
          json_mode: bool = False, temperature: float = 0) -> str:
    """เรียก AI ไม่เกิน attempts ครั้ง ภายในเวลาที่เหลือ · ไม่ได้ (error / คำตอบว่าง) = _AIFailed"""
    for attempt in range(1, attempts + 1):
        left = clock.left()
        if left < MIN_CALL_LEFT:
            break
        try:
            raw = _complete(prompt, label, json_mode=json_mode, timeout=min(cap, left),
                            temperature=temperature)
            if raw:
                return raw
            print(f"[QA] {label}: คำตอบว่าง (ครั้งที่ {attempt})", flush=True)
        except Exception as e:
            print(f"[QA] {label}: {type(e).__name__}: {e} (ครั้งที่ {attempt})", flush=True)
    raise _AIFailed(label)


# ---------------------------------------------------------------- ขั้นย่อย

def _rewrite(history: str, question: str, clock: _Clock) -> str:
    """P1 เติมคำถามต่อเนื่อง · พัง / ผิดรูป = "" (ใช้คำถามที่พิมพ์มา)"""
    try:
        raw = _call(P.rewrite_prompt(history, question), "qa: rewrite", clock, SMALL_TIMEOUT)
    except _AIFailed:
        return ""
    line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), "")
    line = re.sub(r"^คำถามที่เขียนใหม่\s*[:：]\s*", "", line).strip().strip('"\'“”')
    return line if 0 < len(line) <= REWRITE_MAX_CHARS else ""


def _pick(topics: List[Topic], query: str, cap: int, clock: _Clock) -> List[Topic]:
    """P0 เลือกเรื่องจากสารบัญ (เลขในสารบัญเรียง 1..len(topics) ของรายการที่ส่งมา)
    เรื่องเดียว = ไม่ต้องถาม · พัง / อ่านเลขไม่ได้ = เรื่องแรก (แบบทางเดิม "ดีกว่าล้ม")
    """
    if len(topics) == 1:
        return list(topics)
    index = build_chunk_index([t.text for t in topics])
    try:
        raw = _call(P.pick_prompt(index, query, len(topics), cap), "qa: pick", clock, SMALL_TIMEOUT,
                    attempts=2)
        nums = parse_picks(raw, len(topics), cap)
    except _AIFailed:
        raw, nums = "", []
    if not nums:
        print(f"[QA] เลือกเรื่องไม่ได้ ({raw[:60]!r}) ใช้เรื่องแรก", flush=True)
        nums = [1]
    return [topics[n - 1] for n in nums]


def _check(query: str, answer: str, clock: _Clock) -> List[str]:
    """P3 ประเด็นที่ยังขาด · พัง / อ่านไม่ได้ = [] (ถือว่าครบ ไม่เก็บตก)"""
    try:
        raw = _call(P.check_prompt(query, answer), "qa: check", clock, SMALL_TIMEOUT, json_mode=True)
    except _AIFailed:
        return []
    data = safe_json_loads(raw, {})
    items = data.get("missing") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    return [m.strip() for m in items if isinstance(m, str) and m.strip()][:MISSING_MAX]


# บรรทัดหน้าอ้างอิงที่ไม่มีตัวเลข เช่น "[หน้าอ้างอิง: ไม่มี]" (Luna เขียนตอนหาไม่เจอ · ตัวแยกเดิมรับแค่ตัวเลข)
_EMPTY_REF_LINE_RE = re.compile(r"\s*[\[【]\s*หน้าอ้างอิง\s*[:：][^\]】\n]*[\]】][\s】【。]*$")


def _split_answer(raw: str):
    """แยกคำตอบกับเลขหน้า (ตัวแยกเดิมของ /qa) แล้วตัดบรรทัดหน้าอ้างอิงที่ไม่มีตัวเลขทิ้ง"""
    answer, pages = QAService._split_ref_line(raw)
    return _EMPTY_REF_LINE_RE.sub("", answer).strip(), pages


def _pages_in(text: str) -> set:
    return {int(n) for n in _PAGE_NUM_RE.findall(text)}


def _valid_pages(ai_pages: List[int], text: str) -> List[int]:
    """เก็บเฉพาะหน้าที่มีอยู่จริงในเนื้อหาที่ส่งไป (กัน AI มั่วเลขหน้า · แบบทางเดิม)"""
    sent = _pages_in(text)
    return [p for p in ai_pages if p in sent]


def _ranges(topics: List[Topic]) -> List[Dict]:
    return [{"start": t.start, "end": t.end} for t in topics]


def _answer(question: str, turns: List[Dict], topics: List[Topic], cap: int, source_type: str) -> Dict:
    """ขั้น 2–6 ของการถาม 1 ครั้ง (ยังไม่บันทึก) · ขั้นตอบพัง 2 ครั้ง = QAError ai_failed"""
    clock = _Clock()
    history = P.format_history(turns)
    standalone = _rewrite(history, question, clock) if history else ""
    query = standalone or question

    picked = _pick(topics, query, cap, clock)
    source_text = "\n\n".join(t.text for t in picked)
    try:
        raw = _call(P.answer_prompt(source_text, question, history), "qa: answer", clock, ANSWER_TIMEOUT,
                    attempts=2, temperature=0.15)
    except _AIFailed:
        raise QAError("ai_failed", "เชื่อมต่อ AI ไม่ได้ คำถามนี้ยังไม่ถูกบันทึก ลองถามอีกครั้ง", 502)
    answer, ai_pages = _split_answer(raw)
    pages = _valid_pages(ai_pages, source_text)

    # ด่านเช็กว่าตอบครบไหม → เก็บตก 1 รอบ จากเรื่องที่ยังไม่ใช้
    extra: List[Topic] = []
    missing: List[str] = []
    unused = [t for t in topics if t not in picked]
    if unused:
        missing = _check(query, answer, clock)
    if missing and clock.left() >= FILL_MIN_LEFT:
        chosen = _pick(unused, "\n".join(missing), cap, clock)
        fill_text = "\n\n".join(t.text for t in chosen)
        try:
            raw2 = _call(P.fill_prompt(fill_text, query, answer, missing), "qa: fill", clock,
                         ANSWER_TIMEOUT, temperature=0.15)
            merged, fill_pages = _split_answer(raw2)
            extra = chosen
            if merged and not is_not_found(merged):   # รอบเก็บตกก็ไม่พบ = ใช้คำตอบรอบแรกตามเดิม
                answer = merged
                pages = sorted(set(pages) | set(_valid_pages(fill_pages, fill_text)))
        except _AIFailed:
            pass

    if source_type != "pdf" or is_not_found(answer):
        source = ""        # ข้อความพิมพ์เองไม่มีเลขหน้าจริง · ตอบไม่พบไม่โชว์หน้า (05)
    elif pages:
        source = QAService._format_pages(pages)
    else:
        source = ", ".join(chunk_page_range(t.text) for t in picked + extra)

    print(f"[QA] เรื่อง {[(t.start, t.end) for t in picked]} · ขาด {missing} · "
          f"เก็บตก {[(t.start, t.end) for t in extra]} · ที่มา {source!r} · {time.monotonic() - clock.t0:.1f}s",
          flush=True)
    return {"standalone": standalone, "answer": answer, "source": source,
            "pickedRanges": _ranges(picked), "extraRanges": _ranges(extra), "filledMissing": bool(extra)}


# ---------------------------------------------------------------- DB

def _db():
    try:
        return docs_db._get_db()
    except docs_db.DbUnavailable:
        raise QAError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)


def _refs(db, uid: str, doc_id: str):
    cover_ref = docs_db._doc_ref(db, uid, doc_id)
    return cover_ref, cover_ref.collection("qa")


def _recent_turns(qa_coll, n: int = HISTORY_TURNS) -> List[Dict]:
    """n รอบล่าสุด เรียงเก่า → ใหม่ (อ่านจาก DB เอง หน้าเว็บไม่ต้องส่ง)"""
    snaps = list(qa_coll.order_by("createdAt", direction="DESCENDING").limit(n).stream())
    return [{"question": d.get("question", ""), "answer": d.get("answer", "")}
            for d in (s.to_dict() for s in reversed(snaps))]


def _public(qa_id: str, d: Dict) -> Dict:
    return {"id": qa_id, "question": d.get("question", ""), "answer": d.get("answer", ""),
            "source": d.get("source", ""), "createdAt": d.get("createdAt")}


def _save(db, cover_ref, qa_coll, record: Dict) -> Dict:
    """เขียนแฟ้มถาม-ตอบ 1 แฟ้ม + ปกแฟ้ม (qaCount / status / updatedAt) ใน transaction เดียว"""
    qa_ref = qa_coll.document()

    def body(tx):
        snap = cover_ref.get(transaction=tx)
        if not snap.exists:
            raise QAError("not_found", "ไม่พบเอกสาร", 404)
        count = int((snap.to_dict() or {}).get("qaCount") or 0)
        tx.set(qa_ref, {**record, "createdAt": docs_db._now()})
        tx.update(cover_ref, {"qaCount": count + 1, "status": "active", "updatedAt": docs_db._now()})

    try:
        js._in_transaction(db, body)
    except QAError:
        raise
    except Exception as e:
        print(f"[QA] บันทึกไม่สำเร็จ: {type(e).__name__}: {e}", flush=True)
        raise QAError("save_failed", "ตอบได้แต่บันทึกไม่สำเร็จ ลองถามอีกครั้ง", 500)
    snap = qa_ref.get()
    return _public(snap.id, snap.to_dict())


# ---------------------------------------------------------------- ประตู

def ask(uid: str, doc_id: str, question) -> Dict:
    """POST /documents/{docId}/qa · คืนข้อที่บันทึกแล้ว · พังที่ไหนก็ไม่บันทึก"""
    q = question.strip() if isinstance(question, str) else ""
    if not q:
        raise QAError("question_empty", "พิมพ์คำถามก่อน", 400)
    if len(q) > QUESTION_MAX_CHARS:
        raise QAError("question_too_long", f"คำถามยาวเกิน {QUESTION_MAX_CHARS:,} ตัวอักษร", 400)
    db = _db()
    cover_ref, qa_coll = _refs(db, uid, doc_id)
    cover = docs_db.get_cover(uid, doc_id, db=db)
    if cover is None:
        raise QAError("not_found", "ไม่พบเอกสาร", 404)
    try:
        boxes = docs_db.read_chunks(uid, doc_id, cover=cover, db=db)
    except docs_db.DocumentCorrupt as e:
        print(f"[QA] เอกสาร {doc_id} เสียหาย: {e}", flush=True)
        raise QAError("document_corrupt", "ข้อมูลเอกสารเสียหาย อ่านเนื้อหาไม่ได้", 500)
    source_type = cover.get("sourceType", "pdf")
    topics = build_topics(boxes, source_type)
    if not topics:
        raise QAError("document_corrupt", "ข้อมูลเอกสารเสียหาย อ่านเนื้อหาไม่ได้", 500)
    cap = 1 if (cover.get("chunking") or {}).get("method") == "fallback" else P.MAX_PICKED

    result = _answer(q, _recent_turns(qa_coll), topics, cap, source_type)
    return _save(db, cover_ref, qa_coll, {"question": q, **result})


def list_items(uid: str, doc_id: str) -> Dict:
    """GET /documents/{docId}/qa · ทุกข้อ เรียงเก่า → ใหม่"""
    db = _db()
    cover_ref, qa_coll = _refs(db, uid, doc_id)
    if not cover_ref.get().exists:
        raise QAError("not_found", "ไม่พบเอกสาร", 404)
    return {"items": [_public(s.id, s.to_dict()) for s in qa_coll.order_by("createdAt").stream()]}
