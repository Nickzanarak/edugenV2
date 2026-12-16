"""ข้อสอบแบบใหม่ของเอกสาร (รอบ ง · ไฟล์ไอเดีย 03–04 · 01-db-design §6.6, §7, กฎ 1–5, 10, 24–27)

ช่องประจำ users/{uid}/documents/{docId}/slots/quiz = {questions, submits, analysis, job, updatedAt}
- questions: ข้อสอบเรียงตามที่จอแสดง เก็บหลังสลับตัวเลือกแล้ว · คำตอบอยู่ในข้อ (userAnswer) · ล็อกรายข้อ (lockedAt)
- submits:   ทุกครั้งที่กดส่ง {no, at, score, total, kind, added, answers} (แก้บั๊ก 5: คะแนนไม่หายตอนขอเพิ่ม)
             kind = "full" ทำทั้งชุด / "add" ส่งเฉพาะข้อที่ขอเพิ่ม · added = จำนวนข้อที่ส่งรอบนั้น (05-plan07 ข้อ 6.1)
- analysis:  ผลวิเคราะห์จุดอ่อนของการส่งล่าสุด คิดตอนกดส่ง (app/quiz/analysis.py · 05-plan07 ข้อ 4)
- job:       สถานะงานออกข้อสอบ (app/jobs) + requested / added / type / mode / difficulty / choices
ปกแฟ้ม: quizStats (รวม lastFull / prevFull) + reviewPending ช่องบนสุด (ไม่อยู่ใน quizStats เพราะงานออกข้อเขียนทับทั้งก้อน)

เพดาน (หลังบ้านคุมเอง กฎ 10): 15 ข้อต่อชนิด · 30 ข้อต่อเอกสาร · ส่งได้ 100 ครั้ง
ออกข้อสอบ = งานเบื้องหลัง: กดแล้วตอบทันที หน้าเว็บถาม GET ทุก 2–3 วินาที · ทีละ 1 งานต่อเอกสาร
ตัวออกข้อ: โหมดปกติ app/quiz/generator.py · โหมดประยุกต์ app/quiz/applied.py
"""
import datetime
import time
import uuid
from typing import Dict, List, Optional, Tuple

from app.db import documents as docs_db
from app.jobs import job_service as js
from app.quiz import analysis
from app.quiz import shuffle as S
from app.quiz.models import GenInput, GenOutput, QuizRequest

PER_TYPE_MAX = 15        # ต่อชนิดต่อเอกสาร นับรวมทุกครั้งที่กด (03)
DOC_MAX = 30             # เพดานกันพังต่อเอกสาร (เจ้าของเปลี่ยน 2026-12-10 เดิม 100)
SUBMIT_MAX = 100
DEADLINE_SECONDS = 7 * 60   # เลยนี้ไม่เริ่มเรียก AI รอบใหม่ (งานค้างเกิน 10 นาที = พัง)

TYPES = ("mcq", "tf")
MODES = ("source", "applied")
DIFFICULTIES = ("easy", "medium", "hard")
TYPE_TH = {"mcq": "ปรนัย", "tf": "ถูก/ผิด"}
PUBLIC_FIELDS = ("qid", "type", "question", "choices", "answer", "explain",
                 "userAnswer", "lockedAt", "difficulty", "mode")


class QuizError(Exception):
    """คำขอใช้ไม่ได้ · code ให้หน้าเว็บแปลงเป็นข้อความ"""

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
        raise QuizError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)


def _refs(db, uid: str, doc_id: str):
    cover_ref = docs_db._doc_ref(db, uid, doc_id)
    return cover_ref, cover_ref.collection("slots").document("quiz")


REVIEW_SLOT = "review"


def review_ref(cover_ref):
    """ช่องข้อทบทวน slots/review (app/review) · ข้อสอบหลักอ่านไว้นับช่วงที่ทบทวนเสร็จแล้ว"""
    return cover_ref.collection("slots").document(REVIEW_SLOT)


def _utcnow() -> datetime.datetime:
    """เวลาในรายการ (submits) ใช้เวลาเครื่อง เพราะ Firestore ไม่ให้ใช้ SERVER_TIMESTAMP ในรายการ (กฎ 14)"""
    return datetime.datetime.now(datetime.timezone.utc)


def _count(questions: List[Dict], qtype: str) -> int:
    return sum(1 for q in questions if q.get("type") == qtype)


def _round(s: Dict) -> Dict:
    return {"no": s["no"], "score": s["score"], "total": s["total"]}


def _stats(questions: List[Dict], submits: List[Dict]) -> Dict:
    """ตัวเลขบนปกแฟ้ม · lastFull / prevFull = รอบ "ทำทั้งชุด" ล่าสุด / ก่อนหน้า (การส่งเก่าที่ไม่มี kind ไม่นับ)"""
    last = submits[-1] if submits else None
    fulls = [s for s in submits if s.get("kind") == "full"]
    return {"questionCount": len(questions), "submitCount": len(submits),
            "lastScore": last["score"] if last else None, "lastTotal": last["total"] if last else None,
            "lastFull": _round(fulls[-1]) if fulls else None,
            "prevFull": _round(fulls[-2]) if len(fulls) > 1 else None}


def _new_qid(used: set) -> str:
    """เลขประจำข้อ a-z0-9 (ห้ามมีจุด เพราะใช้เป็นกุญแจใน answers · กฎ 13)"""
    while True:
        qid = uuid.uuid4().hex[:10]
        if qid not in used:
            used.add(qid)
            return qid


def parse_request(body) -> QuizRequest:
    """ตรวจคำขอ {type, mode, difficulty, choices, count} · ผิด = bad_request"""
    if not isinstance(body, dict):
        raise QuizError("bad_request", "รูปแบบคำขอไม่ถูกต้อง", 400)
    qtype = str(body.get("type") or "").strip().lower()
    mode = str(body.get("mode") or "source").strip().lower()
    diff = str(body.get("difficulty") or "medium").strip().lower()
    if qtype not in TYPES or mode not in MODES or diff not in DIFFICULTIES:
        raise QuizError("bad_request", "ชนิด รูปแบบ หรือระดับความยากไม่ถูกต้อง", 400)
    try:
        choices = int(body.get("choices") if body.get("choices") is not None else 4)
        count = int(body.get("count") if body.get("count") is not None else 5)
    except (TypeError, ValueError):
        raise QuizError("bad_request", "จำนวนต้องเป็นตัวเลข", 400)
    if not 4 <= choices <= 6 or not 1 <= count <= PER_TYPE_MAX:
        raise QuizError("bad_request", "จำนวนตัวเลือกต้อง 4–6 และจำนวนข้อต้อง 1–15", 400)
    return QuizRequest(type=qtype, mode=mode, difficulty=diff, choices=choices if qtype == "mcq" else 4,
                       count=count)


def room_left(questions: List[Dict], qtype: str) -> int:
    """ยังออกชนิดนี้ได้อีกกี่ข้อ (เพดานต่อชนิด และเพดานต่อเอกสาร)"""
    return max(0, min(PER_TYPE_MAX - _count(questions, qtype), DOC_MAX - len(questions)))


def _quota_check(req: QuizRequest):
    def check(data: Dict) -> None:
        left = room_left(data.get("questions") or [], req.type)
        if req.count > left:
            raise QuizError("quota_full",
                            f"{TYPE_TH[req.type]}สร้างได้อีก {left} ข้อ (รวมสูงสุด {PER_TYPE_MAX} ข้อต่อชนิด)", 409)
    return check


# ---------------------------------------------------------------- มุมมองของหน้าเว็บ

def public_view(slot: Dict) -> Dict:
    return {
        "job": js.view(slot.get("job")),
        "questions": [{k: q.get(k) for k in PUBLIC_FIELDS} for q in slot.get("questions") or []],
        "submits": [{k: s.get(k) for k in ("no", "at", "score", "total", "kind", "added", "answers")}
                    for s in slot.get("submits") or []],
        "analysis": slot.get("analysis"),
    }


# ---------------------------------------------------------------- ผลวิเคราะห์ (05-plan07 ข้อ 4.4)

def _needs_analysis(data: Dict) -> bool:
    """มีการส่งแล้ว แต่ยังไม่มีผลวิเคราะห์ของการส่งล่าสุด (เช่น เอกสารที่ส่งก่อนมีฟีเจอร์นี้)"""
    submits = data.get("submits") or []
    return bool(submits) and (data.get("analysis") or {}).get("round") != submits[-1].get("no")


def _review_ranges(snap) -> Dict:
    return ((snap.to_dict() or {}).get("ranges") or {}) if snap.exists else {}


def _backfill(db, uid: str, doc_id: str, cover_ref, slot_ref) -> Optional[Dict]:
    """คิดผลวิเคราะห์แล้วเขียนเก็บ 1 ครั้ง (ไม่ขยับ updatedAt ลำดับในรายการเอกสารจึงไม่เปลี่ยน)"""
    boxes = docs_db.read_chunks_light(uid, doc_id, db=db)

    def body(tx):
        cover = cover_ref.get(transaction=tx)
        snap = slot_ref.get(transaction=tx)
        review = review_ref(cover_ref).get(transaction=tx)
        if not cover.exists:
            raise QuizError("not_found", "ไม่พบเอกสาร", 404)
        data = (snap.to_dict() or {}) if snap.exists else {}
        if not _needs_analysis(data):
            return data.get("analysis")
        result = analysis.compute(data.get("questions") or [], data["submits"], boxes,
                                  (cover.to_dict() or {}).get("sourceType"))
        tx.update(slot_ref, {"analysis": result})
        tx.update(cover_ref, {"reviewPending": analysis.review_pending(result, _review_ranges(review))})
        return result

    return js._in_transaction(db, body)


def ensure_analysis(uid: str, doc_id: str) -> Optional[Dict]:
    """ผลวิเคราะห์ของการส่งล่าสุด (เติมให้ถ้ายังไม่มี) · ยังไม่เคยส่ง = None"""
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    snap = slot_ref.get()
    data = (snap.to_dict() or {}) if snap.exists else {}
    if _needs_analysis(data):
        return _backfill(db, uid, doc_id, cover_ref, slot_ref)
    return data.get("analysis")


# ---------------------------------------------------------------- เริ่มงาน / ถามสถานะ

def start(uid: str, doc_id: str, body) -> Tuple[Dict, Optional[str], QuizRequest]:
    """กดสร้างข้อสอบ: ตรวจเพดาน + จองงานใน transaction เดียว
    คืน (สิ่งที่ตอบหน้าเว็บ, jobId ที่ต้องรันเบื้องหลัง หรือ None ถ้ามีงานทำอยู่แล้ว, คำขอ)
    """
    req = parse_request(body)
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    extra = {"requested": req.count, "added": 0, "type": req.type, "mode": req.mode,
             "difficulty": req.difficulty, "choices": req.choices}
    try:
        c = js.claim(db, slot_ref, once=False, cover_ref=cover_ref, extra=extra, check=_quota_check(req))
    except js.TargetMissing:
        raise QuizError("not_found", "ไม่พบเอกสาร", 404)
    return public_view(c.slot), (c.job["jobId"] if c.outcome == "started" else None), req


def get(uid: str, doc_id: str) -> Dict:
    """หน้าเว็บถามซ้ำทุก 2–3 วินาที · งานค้างเกิน 10 นาที จดเป็นพังตรงนี้"""
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    if not cover_ref.get().exists:
        raise QuizError("not_found", "ไม่พบเอกสาร", 404)
    js.expire_if_stale(db, slot_ref)
    snap = slot_ref.get()
    data = (snap.to_dict() or {}) if snap.exists else {}
    if _needs_analysis(data):          # ปกติแค่เทียบเลขรอบ ไม่อ่านกล่องก้อน
        data = {**data, "analysis": _backfill(db, uid, doc_id, cover_ref, slot_ref)}
    return public_view(data)


# ---------------------------------------------------------------- งานเบื้องหลัง

def _generate(inp: GenInput) -> GenOutput:
    """เลือกตัวออกข้อตามโหมด (เทสต์แทนฟังก์ชันนี้ด้วยตัวปลอมได้)"""
    if inp.req.mode == "applied":
        from app.quiz import applied
        return applied.generate(inp)
    from app.quiz import generator
    return generator.generate(inp)


def _stored(q: Dict, req: QuizRequest, used: set) -> Dict:
    """ข้อที่สลับแล้ว → รูปที่เก็บใน slots/quiz (01 §6.6) · ที่มาติดหลังขั้น AI (กฎ 4)"""
    return {
        "qid": _new_qid(used),
        "type": q["type"],
        "question": q["question"],
        "choices": q.get("choices"),
        "answer": q["answer"],
        "explain": q.get("explain") or "",
        "userAnswer": None,
        "lockedAt": None,
        "difficulty": req.difficulty,
        "mode": req.mode,
        "base": q.get("base"),
        "sourceChunk": q.get("sourceChunk"),
        "sourcePages": q.get("sourcePages") or "",
    }


def _appender(req: QuizRequest, items: List[Dict]):
    """ต่อท้ายข้อใหม่ (สลับแล้ว) ในการปิดงาน · คิดจากข้อมูลที่อ่านใน transaction เดียวกัน"""
    def apply(data: Dict):
        questions = list(data.get("questions") or [])
        submits = list(data.get("submits") or [])
        picked = [q for q in items if q.get("type") == req.type][:room_left(questions, req.type)]
        used = {q.get("qid") for q in questions}
        new = [_stored(q, req, used) for q in S.shuffle_batch(picked)]
        questions += new
        now = docs_db._now()
        return ({"questions": questions, "updatedAt": now},
                {"added": len(new)},
                {"quizStats": _stats(questions, submits), "status": "active", "updatedAt": now})
    return apply


def _work(db, uid: str, doc_id: str, req: QuizRequest, step, started: float):
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    cover = docs_db.get_cover(uid, doc_id, db=db)
    if cover is None:
        raise js.JobError("not_found", "ไม่พบเอกสาร")
    try:
        boxes = docs_db.read_chunks(uid, doc_id, cover=cover, db=db)
    except docs_db.DocumentCorrupt as e:
        print(f"[QUIZ] เอกสาร {doc_id} เสียหาย: {e}", flush=True)
        raise js.JobError("document_corrupt", "ข้อมูลเอกสารเสียหาย อ่านเนื้อหาไม่ได้")
    snap = slot_ref.get()
    existing = list((snap.to_dict() or {}).get("questions") or []) if snap.exists else []

    def save_topics(no: int, topics: Dict) -> None:
        docs_db.save_chunk_topics(uid, doc_id, no, topics, db=db)

    out = _generate(GenInput(req=req, cover=cover, boxes=boxes, existing=existing, save_topics=save_topics,
                             step=step, deadline=started + DEADLINE_SECONDS))
    print(f"[QUIZ] {doc_id}: ขอ {req.count} ได้ {len(out.items)} · เรียก AI {out.ai_calls} ครั้ง"
          f" พัง {out.ai_errors}", flush=True)
    if not out.items:
        if out.ai_calls and out.ai_errors >= out.ai_calls:
            raise js.JobError("ai_failed", "AI ไม่ตอบกลับ กดลองใหม่ได้")
        raise js.JobError("no_new_questions", "ไม่พบข้อใหม่ที่ไม่ซ้ำข้อเดิม เนื้อหาอาจถูกถามครบแล้ว")
    return _appender(req, out.items)


def run(uid: str, doc_id: str, job_id: str, req: QuizRequest) -> None:
    """รันงานออกข้อสอบ 1 งาน (เรียกจาก BackgroundTasks) · ห้ามโยน error ออก"""
    started = time.monotonic()
    try:
        db = docs_db._get_db()
    except Exception as e:  # DB หาย: งานค้าง running แล้ว 10 นาทีถือว่าพังเอง
        print(f"[QUIZ] เริ่มงานไม่ได้: {type(e).__name__}: {e}", flush=True)
        return
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    js.run(db, slot_ref, job_id, lambda step: _work(db, uid, doc_id, req, step, started),
           cover_ref=cover_ref, label=f"quiz {doc_id}")
    print(f"[TIME] {'quiz: job ทั้งหมด':<22} {time.monotonic() - started:7.2f}s | {doc_id}", flush=True)


# ---------------------------------------------------------------- ทำข้อสอบ

def _valid_answer(q: Dict, value) -> Optional[str]:
    if value is None or value == "":
        return None
    v = str(value).strip()
    if q.get("type") == "mcq":
        if v in S.LETTERS[:len(q.get("choices") or [])]:
            return v
    else:
        ans = S.tf_answer(v)
        if ans is not None:
            return ans
    raise QuizError("bad_answer", "คำตอบไม่ถูกต้อง", 400)


def _read_for_update(tx, cover_ref, slot_ref) -> Dict:
    cover = cover_ref.get(transaction=tx)
    snap = slot_ref.get(transaction=tx)
    if not cover.exists:
        raise QuizError("not_found", "ไม่พบเอกสาร", 404)
    return (snap.to_dict() or {}) if snap.exists else {}


def save_answers(uid: str, doc_id: str, answers) -> None:
    """บันทึกคำตอบที่เลือกแต่ยังไม่ส่ง {qid: คำตอบ} (None = ล้าง) · ข้อที่ล็อกแล้วไม่รับ"""
    if not isinstance(answers, dict) or not answers:
        raise QuizError("bad_request", "ต้องส่ง {qid: คำตอบ} อย่างน้อย 1 ข้อ", 400)
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)

    def body(tx):
        data = _read_for_update(tx, cover_ref, slot_ref)
        questions = [dict(q) for q in data.get("questions") or []]
        by_id = {q.get("qid"): q for q in questions}
        for qid, value in answers.items():
            q = by_id.get(qid)
            if q is None:
                raise QuizError("unknown_question", "ไม่พบข้อนี้", 404)
            if q.get("lockedAt") is not None:
                raise QuizError("question_locked", "ข้อนี้ส่งแล้ว แก้คำตอบไม่ได้", 409)
            q["userAnswer"] = _valid_answer(q, value)
        tx.update(slot_ref, {"questions": questions})

    js._in_transaction(db, body)


def submit(uid: str, doc_id: str) -> Dict:
    """กดส่ง: ต้องตอบครบทุกข้อที่ยังไม่ล็อก · คิดคะแนนจากทุกข้อตอนนั้น (แบบเดิม) · ล็อกข้อที่เพิ่งส่ง
    เก็บเป็นครั้งใหม่ใน submits + ผลวิเคราะห์ + อัปเดต quizStats / reviewPending บนปก ใน transaction เดียว
    """
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    boxes = docs_db.read_chunks_light(uid, doc_id, db=db)   # ไว้ตั้งชื่อช่วง · กล่องก้อนไม่เปลี่ยนหลังสร้าง

    def body(tx):
        # อ่านให้ครบก่อนเขียน (Firestore ไม่ให้อ่านหลังเขียนใน transaction)
        cover = cover_ref.get(transaction=tx)
        snap = slot_ref.get(transaction=tx)
        review = review_ref(cover_ref).get(transaction=tx)
        if not cover.exists:
            raise QuizError("not_found", "ไม่พบเอกสาร", 404)
        data = (snap.to_dict() or {}) if snap.exists else {}
        questions = [dict(q) for q in data.get("questions") or []]
        submits = list(data.get("submits") or [])
        open_qs = [q for q in questions if q.get("lockedAt") is None]
        if not open_qs:
            raise QuizError("nothing_to_submit", "ไม่มีข้อที่ยังไม่ได้ส่ง", 409)
        if any(not q.get("userAnswer") for q in open_qs):
            raise QuizError("incomplete", "ตอบให้ครบทุกข้อก่อนส่ง", 400)
        if len(submits) >= SUBMIT_MAX:
            raise QuizError("submit_limit", f"ส่งได้ไม่เกิน {SUBMIT_MAX} ครั้งต่อเอกสาร", 409)
        no = max((s.get("no", 0) for s in submits), default=0) + 1
        for q in open_qs:
            q["lockedAt"] = no
        score = sum(1 for q in questions
                    if str(q.get("userAnswer") or "").lower() == str(q.get("answer") or "").lower())
        result = {"no": no, "score": score, "total": len(questions)}
        submits.append({**result, "at": _utcnow(),
                        "kind": "full" if len(open_qs) == len(questions) else "add", "added": len(open_qs),
                        "answers": {q["qid"]: q.get("userAnswer") for q in questions}})
        found = analysis.compute(questions, submits, boxes, (cover.to_dict() or {}).get("sourceType"))
        now = docs_db._now()
        tx.update(slot_ref, {"questions": questions, "submits": submits, "analysis": found, "updatedAt": now})
        tx.update(cover_ref, {"quizStats": _stats(questions, submits),
                              "reviewPending": analysis.review_pending(found, _review_ranges(review)),
                              "status": "active", "updatedAt": now})
        return result

    return js._in_transaction(db, body)


def retake(uid: str, doc_id: str) -> Dict:
    """ทำข้อสอบใหม่: ล้างคำตอบและการล็อกทุกข้อ · submits เดิมเก็บไว้ครบ · ไม่เรียก AI (02 §6.2 X6)"""
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)

    def body(tx):
        data = _read_for_update(tx, cover_ref, slot_ref)
        questions = [{**q, "userAnswer": None, "lockedAt": None} for q in data.get("questions") or []]
        if questions:
            tx.update(slot_ref, {"questions": questions})
        return {**data, "questions": questions}

    return public_view(js._in_transaction(db, body))
