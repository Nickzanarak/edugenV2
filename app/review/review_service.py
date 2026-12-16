"""ข้อทบทวนรายช่วง (05-plan07-design ข้อ 5) · ช่อง users/{uid}/documents/{docId}/slots/review

ช่อง review = {ranges, job, updatedAt}
- ranges: กุญแจ = เลขก้อนเป็นข้อความ ("3") · มีรายการ = ใช้สิทธิ์ของช่วงนั้นไปแล้ว (ครั้งเดียวตลอดอายุเล่ม)
    {chunk, label, topics, moreTopics, requested, got, difficulty, choices, questions,
     firstTryCorrect, status: open/done, createdAt, finishedAt}
    ข้อ = {qid, type, question, choices, answer, explain, sourceChunk, sourcePages,
           draft (คำตอบที่เลือกไว้ก่อนกดตรวจครั้งแรก), tries (คำตอบที่ตรวจแล้ว เรียงตามเวลา)}
- job: งานออกข้อทบทวน (app/jobs) + chunk / requested / added · ทีละ 1 งานต่อเล่ม (คนละช่องกับข้อสอบหลัก)

ออกข้อ: ตัวออกข้อเดิม (generator.generate) ไม่มี prompt ใหม่ · ค่าตายตัว โหมดปกติ ระดับปานกลาง ปรนัย 4 ตัวเลือก
  ปรนัย 2 ข้อก่อน แล้วถูก/ผิด 2 ข้อ · ส่งกล่องก้อนไปกล่องเดียว จึงออกจากช่วงนั้นเท่านั้น
  ได้ 0 ข้อ = งานพัง ไม่สร้างรายการ สิทธิ์ยังอยู่
ข้อทบทวนไม่นับในเพดาน 30 ข้อ ไม่อยู่ในกราฟ และไม่เปลี่ยนสถานะช่วงในผลวิเคราะห์
"""
import time
from typing import Dict, List, Optional, Tuple

from app.db import documents as docs_db
from app.jobs import job_service as js
from app.quiz import analysis
from app.quiz import doc_quiz as dq
from app.quiz import shuffle as S
from app.quiz.models import GenInput, GenOutput, QuizRequest

MCQ_COUNT = 2
TF_COUNT = 2
REQUESTED = MCQ_COUNT + TF_COUNT
DIFFICULTY = "medium"      # ตายตัว (เจ้าของเคาะ 2026-12-16) ไม่ดูค่าที่เคยเลือกตอนออกข้อสอบหลัก
CHOICES = 4

PUBLIC_QUESTION = ("qid", "type", "question", "choices", "answer", "explain", "draft", "tries")
PUBLIC_RANGE = ("chunk", "label", "topics", "moreTopics", "requested", "got", "difficulty", "choices",
                "firstTryCorrect", "status", "createdAt", "finishedAt")


class ReviewError(Exception):
    """คำขอใช้ไม่ได้ · code ให้หน้าเว็บแปลงเป็นข้อความ (รูปเดียวกับ QuizError)"""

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
        raise ReviewError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)


def _refs(db, uid: str, doc_id: str):
    """(ปกแฟ้ม, ช่องข้อสอบหลัก, ช่องข้อทบทวน)"""
    cover_ref = docs_db._doc_ref(db, uid, doc_id)
    return cover_ref, cover_ref.collection("slots").document("quiz"), dq.review_ref(cover_ref)


def _from_quiz(e: dq.QuizError) -> ReviewError:
    return ReviewError(e.code, e.message, e.status)


def _parse_chunk(body) -> int:
    """body {"chunk": เลขก้อน} · เลขต้องเป็นจำนวนเต็มบวก"""
    chunk = body.get("chunk") if isinstance(body, dict) else None
    if isinstance(chunk, bool) or not isinstance(chunk, int) or chunk < 1:
        raise ReviewError("bad_request", "ต้องส่ง {chunk: เลขช่วง}", 400)
    return chunk


def _is_weak(found: Optional[Dict], chunk: int) -> bool:
    return any(r.get("chunk") == chunk and r.get("status") == "weak"
               for r in (found or {}).get("ranges") or [])


# ---------------------------------------------------------------- มุมมองของหน้าเว็บ

def _public_range(entry: Dict) -> Dict:
    out = {k: entry.get(k) for k in PUBLIC_RANGE}
    out["questions"] = [{k: q.get(k) for k in PUBLIC_QUESTION} for q in entry.get("questions") or []]
    return out


def public_view(slot: Dict) -> Dict:
    """{job, ranges} · ไม่ส่ง jobId / sourceChunk / sourcePages (แบบเดียวกับข้อสอบหลัก)"""
    return {"job": js.view(slot.get("job")),
            "ranges": {k: _public_range(v) for k, v in (slot.get("ranges") or {}).items()}}


# ---------------------------------------------------------------- เริ่มงาน / ถามสถานะ

def get(uid: str, doc_id: str) -> Dict:
    """หน้าเว็บถามซ้ำทุก 2–3 วินาทีตอนมีงาน · งานค้างเกิน 10 นาที จดเป็นพังตรงนี้"""
    db = _db()
    cover_ref, _, review = _refs(db, uid, doc_id)
    if not cover_ref.get().exists:
        raise ReviewError("not_found", "ไม่พบเอกสาร", 404)
    js.expire_if_stale(db, review)
    snap = review.get()
    return public_view((snap.to_dict() or {}) if snap.exists else {})


def start(uid: str, doc_id: str, body) -> Tuple[Dict, Optional[str], int]:
    """กดทบทวน 1 ช่วง · คืน (สิ่งที่ตอบหน้าเว็บ, jobId ที่ต้องรันเบื้องหลัง หรือ None ถ้ามีงานทำอยู่แล้ว, เลขก้อน)

    ด่าน 1 (ก่อนจอง): ช่วงต้อง "พลาด" ในผลวิเคราะห์ล่าสุด (เติมผลให้ก่อนถ้าเอกสารเก่ายังไม่มี)
    ด่าน 2 (ใน transaction จองงาน): ช่วงนี้ยังไม่มีรายการ (กดได้ครั้งเดียวต่อช่วง)
    """
    chunk = _parse_chunk(body)
    db = _db()
    cover_ref, _, review = _refs(db, uid, doc_id)
    if not cover_ref.get().exists:
        raise ReviewError("not_found", "ไม่พบเอกสาร", 404)
    try:
        found = dq.ensure_analysis(uid, doc_id)
    except dq.QuizError as e:
        raise _from_quiz(e)
    if not _is_weak(found, chunk):
        raise ReviewError("review_not_allowed", "ทบทวนได้เฉพาะช่วงที่พลาดในการส่งครั้งล่าสุด", 409)

    def check(data: Dict) -> None:
        if str(chunk) in (data.get("ranges") or {}):
            raise ReviewError("review_not_allowed", "ช่วงนี้ทบทวนไปแล้ว (กดได้ครั้งเดียวต่อช่วง)", 409)

    extra = {"chunk": chunk, "requested": REQUESTED, "added": 0}
    try:
        c = js.claim(db, review, once=False, cover_ref=cover_ref, extra=extra, check=check)
    except js.TargetMissing:
        raise ReviewError("not_found", "ไม่พบเอกสาร", 404)
    return public_view(c.slot), (c.job["jobId"] if c.outcome == "started" else None), chunk


# ---------------------------------------------------------------- งานเบื้องหลัง

def _generate(inp: GenInput) -> GenOutput:
    """ตัวออกข้อโหมดปกติตัวเดิม (เทสต์แทนฟังก์ชันนี้ด้วยตัวปลอมได้)"""
    from app.quiz import generator
    return generator.generate(inp)


def _all_review_questions(data: Dict) -> List[Dict]:
    return [q for e in (data.get("ranges") or {}).values() for q in e.get("questions") or []]


def _stored(q: Dict, used: set) -> Dict:
    return {
        "qid": dq._new_qid(used),
        "type": q["type"],
        "question": q["question"],
        "choices": q.get("choices"),
        "answer": q["answer"],
        "explain": q.get("explain") or "",
        "sourceChunk": q.get("sourceChunk"),
        "sourcePages": q.get("sourcePages") or "",
        "draft": None,
        "tries": [],
    }


def _creator(chunk: int, box: Dict, source_type: Optional[str], items: List[Dict]):
    """สร้างรายการของช่วงในการปิดงาน · มีรายการอยู่แล้ว (กดซ้อน) = ไม่เขียนทับ"""
    def apply(data: Dict):
        ranges = dict(data.get("ranges") or {})
        if str(chunk) in ranges:
            return None, {"added": 0}, None
        used = {q.get("qid") for q in _all_review_questions(data)}
        # สลับทีละชนิด (แบบข้อสอบหลักที่ออกทีละชนิด) ปรนัยจึงอยู่ก่อนถูก/ผิดเสมอ
        mixed = [q for t in ("mcq", "tf") for q in S.shuffle_batch([x for x in items if x["type"] == t])]
        questions = [_stored(q, used) for q in mixed]
        topics, more = analysis.range_topics(box)
        ranges[str(chunk)] = {
            "chunk": chunk,
            "label": analysis.range_label(box, source_type),
            "topics": topics,
            "moreTopics": more,
            "requested": REQUESTED,
            "got": len(questions),
            "difficulty": DIFFICULTY,
            "choices": CHOICES,
            "questions": questions,
            "firstTryCorrect": None,
            "status": "open",
            "createdAt": dq._utcnow(),
            "finishedAt": None,
        }
        return {"ranges": ranges, "updatedAt": docs_db._now()}, {"added": len(questions)}, None
    return apply


def _work(db, uid: str, doc_id: str, chunk: int, step, started: float):
    cover_ref, quiz, review = _refs(db, uid, doc_id)
    cover = docs_db.get_cover(uid, doc_id, db=db)
    if cover is None:
        raise js.JobError("not_found", "ไม่พบเอกสาร")
    try:
        box = docs_db.read_chunk(uid, doc_id, chunk, cover=cover, db=db)
    except docs_db.DocumentCorrupt as e:
        print(f"[REVIEW] เอกสาร {doc_id} เสียหาย: {e}", flush=True)
        raise js.JobError("document_corrupt", "ข้อมูลเอกสารเสียหาย อ่านเนื้อหาไม่ได้")
    q_snap, r_snap = quiz.get(), review.get()
    # กันซ้ำ: ข้อสอบหลักทุกข้อ + ข้อทบทวนทุกข้อของทุกช่วงในเล่มนี้
    existing = (list((q_snap.to_dict() or {}).get("questions") or []) if q_snap.exists else []) \
        + (_all_review_questions(r_snap.to_dict() or {}) if r_snap.exists else [])

    def save_topics(no: int, topics: Dict) -> None:
        docs_db.save_chunk_topics(uid, doc_id, no, topics, db=db)

    items: List[Dict] = []
    calls = errors = 0
    for qtype, count in (("mcq", MCQ_COUNT), ("tf", TF_COUNT)):
        step(qtype)                       # หน้าเว็บโชว์ "ออกปรนัย" → "ออกถูก/ผิด"
        req = QuizRequest(type=qtype, mode="source", difficulty=DIFFICULTY, choices=CHOICES, count=count)
        out = _generate(GenInput(req=req, cover=cover, boxes=[box], existing=existing + items,
                                 save_topics=save_topics, step=lambda _name: None,   # ขั้นของตัวออกข้อไม่ทับ
                                 deadline=started + dq.DEADLINE_SECONDS))
        items += [q for q in out.items if q.get("type") == qtype][:count]
        calls += out.ai_calls
        errors += out.ai_errors
    print(f"[REVIEW] {doc_id} ช่วง {chunk}: ได้ {len(items)}/{REQUESTED} · เรียก AI {calls} ครั้ง พัง {errors}",
          flush=True)
    if not items:
        if calls and errors >= calls:
            raise js.JobError("ai_failed", "AI ไม่ตอบกลับ กดลองใหม่ได้")
        raise js.JobError("no_new_questions", "ไม่พบข้อใหม่ที่ไม่ซ้ำข้อเดิม กดลองใหม่ได้")
    # box["topics"] อัปเดตแล้วถ้าตัวออกข้อเพิ่งสกัดหัวข้อของก้อนนี้
    return _creator(chunk, box, cover.get("sourceType"), items)


def run(uid: str, doc_id: str, job_id: str, chunk: int) -> None:
    """รันงานออกข้อทบทวน 1 งาน (เรียกจาก BackgroundTasks) · ห้ามโยน error ออก"""
    started = time.monotonic()
    try:
        db = docs_db._get_db()
    except Exception as e:  # DB หาย: งานค้าง running แล้ว 10 นาทีถือว่าพังเอง
        print(f"[REVIEW] เริ่มงานไม่ได้: {type(e).__name__}: {e}", flush=True)
        return
    cover_ref, _, review = _refs(db, uid, doc_id)
    js.run(db, review, job_id, lambda step: _work(db, uid, doc_id, chunk, step, started),
           cover_ref=cover_ref, label=f"review {doc_id} ช่วง {chunk}")
    print(f"[TIME] {'review: job ทั้งหมด':<22} {time.monotonic() - started:7.2f}s | {doc_id}", flush=True)


# ---------------------------------------------------------------- ตอบ / ตรวจ / ตอบใหม่ (05-plan07 ข้อ 5.2, 5.6)

def _valid(q: Dict, value) -> Optional[str]:
    """ปรนัย = ก–ฉ ตามจำนวนตัวเลือก · ถูก/ผิด = true / false (กติกาเดียวกับข้อสอบหลัก)"""
    try:
        return dq._valid_answer(q, value)
    except dq.QuizError as e:
        raise _from_quiz(e)


def _right(q: Dict, ans) -> bool:
    return str(ans or "").lower() == str(q.get("answer") or "").lower()


def _finished(entry: Dict) -> bool:
    """จบ = ปรนัยทุกข้อคำตอบล่าสุดถูก + ถูก/ผิดทุกข้อตอบแล้ว 1 ครั้ง"""
    qs = entry.get("questions") or []
    return bool(qs) and all(
        bool(q.get("tries")) and (q.get("type") != "mcq" or _right(q, q["tries"][-1])) for q in qs)


def _update_range(uid: str, doc_id: str, chunk: int, change) -> Dict:
    """อ่าน-แก้-เขียนรายการของช่วงใน transaction เดียว · change(entry) แก้สำเนาของรายการได้เลย
    เพิ่งจบ → status done + finishedAt + reviewPending บนปก ในครั้งเดียวกัน
    """
    db = _db()
    cover_ref, quiz, review = _refs(db, uid, doc_id)

    def body(tx):
        # อ่านให้ครบก่อนเขียน (Firestore ไม่ให้อ่านหลังเขียนใน transaction)
        cover = cover_ref.get(transaction=tx)
        snap = review.get(transaction=tx)
        q_snap = quiz.get(transaction=tx)
        if not cover.exists:
            raise ReviewError("not_found", "ไม่พบเอกสาร", 404)
        ranges = dict(((snap.to_dict() or {}).get("ranges") or {}) if snap.exists else {})
        old = ranges.get(str(chunk))
        if old is None:
            raise ReviewError("not_found", "ไม่พบข้อทบทวนของช่วงนี้", 404)
        entry = {**old, "questions": [{**q, "tries": list(q.get("tries") or [])}
                                      for q in old.get("questions") or []]}
        change(entry)
        ranges[str(chunk)] = entry
        if entry.get("status") != "done" and entry.get("firstTryCorrect") is not None and _finished(entry):
            entry["status"] = "done"
            entry["finishedAt"] = dq._utcnow()
            found = (q_snap.to_dict() or {}).get("analysis") if q_snap.exists else None
            tx.update(cover_ref, {"reviewPending": analysis.review_pending(found, ranges)})
        tx.update(review, {"ranges": ranges})
        return entry

    return _public_range(js._in_transaction(db, body))


def _find(entry: Dict, qid) -> Dict:
    q = next((x for x in entry["questions"] if x.get("qid") == qid), None)
    if q is None:
        raise ReviewError("unknown_question", "ไม่พบข้อนี้", 404)
    return q


def save_draft(uid: str, doc_id: str, chunk: int, answers) -> None:
    """บันทึกคำตอบที่เลือกก่อนกดตรวจครั้งแรก {qid: คำตอบ} (None = ล้าง) · ข้อที่ตรวจแล้วไม่รับ"""
    if not isinstance(answers, dict) or not answers:
        raise ReviewError("bad_request", "ต้องส่ง {qid: คำตอบ} อย่างน้อย 1 ข้อ", 400)

    def change(entry: Dict) -> None:
        for qid, value in answers.items():
            q = _find(entry, qid)
            if q["tries"]:
                raise ReviewError("question_locked", "ข้อนี้ตรวจแล้ว แก้คำตอบที่เลือกไว้ไม่ได้", 409)
            q["draft"] = _valid(q, value)

    _update_range(uid, doc_id, chunk, change)


def check(uid: str, doc_id: str, chunk: int) -> Dict:
    """ตรวจครั้งแรก จากคำตอบที่บันทึกไว้ (draft) · ต้องตอบครบทุกข้อ · คืนรายการของช่วง"""
    def change(entry: Dict) -> None:
        qs = entry["questions"]
        if entry.get("firstTryCorrect") is not None or any(q["tries"] for q in qs):
            raise ReviewError("already_checked", "ตรวจคำตอบไปแล้ว", 409)
        if any(not q.get("draft") for q in qs):
            raise ReviewError("incomplete", "ตอบให้ครบทุกข้อก่อนตรวจ", 400)
        for q in qs:
            q["tries"] = [q["draft"]]
            q["draft"] = None
        entry["firstTryCorrect"] = sum(1 for q in qs if _right(q, q["tries"][0]))

    return _update_range(uid, doc_id, chunk, change)


def retry(uid: str, doc_id: str, chunk: int, qid, answer) -> Dict:
    """ตอบปรนัยใหม่ 1 ข้อ: ได้เฉพาะข้อที่ตรวจแล้วและคำตอบล่าสุดยังผิด · ห้ามเลือกตัวที่เคยเลือก · ถูก/ผิดตอบใหม่ไม่ได้"""
    def change(entry: Dict) -> None:
        q = _find(entry, qid)
        if q.get("type") != "mcq" or not q["tries"] or _right(q, q["tries"][-1]):
            raise ReviewError("retry_not_allowed", "ข้อนี้ตอบใหม่ไม่ได้", 409)
        value = _valid(q, answer)
        if value is None:
            raise ReviewError("bad_answer", "คำตอบไม่ถูกต้อง", 400)
        if value in q["tries"]:
            raise ReviewError("retry_not_allowed", "ตัวเลือกนี้เลือกไปแล้ว", 409)
        q["tries"].append(value)

    return _update_range(uid, doc_id, chunk, change)
