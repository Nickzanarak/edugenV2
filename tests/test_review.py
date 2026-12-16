"""เทสต์ข้อทบทวน: ช่อง slots/review + งานออกข้อทบทวน (app/review · 05-plan07-design ข้อ 5)
Firestore ปลอม · ตัวออกข้อปลอม · ไม่เสียเงิน

กติกา (เจ้าของเคาะแล้ว):
- กดได้เฉพาะช่วงที่ "พลาด" ในผลวิเคราะห์ล่าสุด · ครั้งเดียวต่อช่วง ตลอดอายุเล่ม
- โหมดปกติเสมอ ระดับปานกลาง ปรนัย 4 ตัวเลือก · ปรนัย 2 + ถูก/ผิด 2 · ออกจากกล่องก้อนนั้นกล่องเดียว
- ได้ 0 ข้อ = งานพัง ไม่สร้างรายการ สิทธิ์ยังอยู่
"""
import pytest

import app.chunking.topic_chunker as tc
import app.db.documents as dd
import app.jobs.job_service as js
import app.quiz.doc_quiz as dq
import app.review.review_service as rs
from app.quiz import shuffle as S
from app.quiz.models import GenOutput
from tests.fake_firestore import FakeFirestore, fake_transactional

UID = "test-user"


def _pdf_text(n_pages, chars_per_page=1200):
    return "\n\n".join(f"[หน้า {i}]\n" + (f"p{i} " + "ก" * chars_per_page)[:chars_per_page]
                       for i in range(1, n_pages + 1))


def _make_doc():
    """เอกสาร 20 หน้า 3 ก้อน: 1-6 · 7-14 · 15-20"""
    text = _pdf_text(20)
    plan = tc.plan_chunks(text, "pdf", ask_ai=lambda p: "1-6, 7-14, 15-20")
    rec = dd.build_records(file_name="เล่ม.pdf", source_type="pdf", text=text, plan=plan)
    return dd.create_document(UID, rec)


class Gen:
    """ตัวออกข้อปลอม · เฉลย ก / true ก่อนสลับ
    ข้อสอบหลัก (ได้หลายกล่อง): ข้อที่ i มาจากก้อน main_chunks[i % n] · ข้อทบทวน (กล่องเดียว): มาจากก้อนนั้น
    """

    def __init__(self, main_chunks=(1, 2)):
        self.calls = []
        self.give = {}            # {"mcq": k, "tf": k} = ให้ไม่ครบ · ไม่มี = ตามที่ขอ
        self.ai_calls = 1
        self.ai_errors = 0
        self.during = None        # รันระหว่างออกข้อ (เช่น อ่านขั้นที่หน้าเว็บเห็น)
        self.main_chunks = main_chunks
        self.n = 0

    def __call__(self, inp):
        self.calls.append(inp)
        inp.step("topics")        # ตัวออกข้อจริงบอกขั้นของมันเอง ต้องไม่ไปทับขั้นของงานทบทวน
        if self.during:
            self.during(inp)
        req = inp.req
        k = self.give.get(req.type, req.count)
        items = []
        for i in range(k):
            self.n += 1
            chunk = inp.boxes[0]["no"] if len(inp.boxes) == 1 else self.main_chunks[i % len(self.main_chunks)]
            if req.type == "mcq":
                q = {"type": "mcq", "question": f"คำถามที่ {self.n}",
                     "choices": [f"ถูก {self.n}"] + [f"ผิด {self.n}-{j}" for j in range(req.choices - 1)],
                     "answer": "ก", "explain": "อธิบาย"}
            else:
                q = {"type": "tf", "question": f"ข้อความที่ {self.n}", "choices": None,
                     "answer": "true", "explain": "อธิบาย"}
            items.append({**q, "sourceChunk": chunk, "sourcePages": f"ก้อน {chunk}"})
        return GenOutput(items=items, ai_calls=self.ai_calls, ai_errors=self.ai_errors)


@pytest.fixture
def env(monkeypatch):
    db = FakeFirestore()
    main, rev = Gen(), Gen()
    monkeypatch.setattr(dd, "_get_db", lambda: db)
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    monkeypatch.setattr(dq, "_generate", main)
    monkeypatch.setattr(rs, "_generate", rev)
    return db, main, rev


# ---------------------------------------------------------------- ตัวช่วย

def _cover_ref(db, doc):
    return db.collection("users").document(UID).collection("documents").document(doc)


def _slot(db, doc, name):
    snap = _cover_ref(db, doc).collection("slots").document(name).get()
    return snap.to_dict() if snap.exists else {}


def _wrong(q):
    if q["type"] == "mcq":
        return next(x for x in S.LETTERS[:len(q["choices"])] if x != q["answer"])
    return "false" if q["answer"] == "true" else "true"


def _main_round(db, doc, wrong_chunks, count=4):
    """ออกข้อสอบหลัก (ถ้ายังไม่มี) แล้วส่ง · ข้อจากก้อนใน wrong_chunks ตอบผิด ที่เหลือตอบถูก"""
    if not _slot(db, doc, "quiz").get("questions"):
        view, job_id, req = dq.start(UID, doc, {"type": "mcq", "count": count})
        dq.run(UID, doc, job_id, req)
    qs = [q for q in _slot(db, doc, "quiz")["questions"] if q["lockedAt"] is None]
    dq.save_answers(UID, doc, {q["qid"]: (_wrong(q) if q["sourceChunk"] in wrong_chunks else q["answer"])
                               for q in qs})
    return dq.submit(UID, doc)


def _weak_doc(db, wrong_chunks=(1,)):
    """เอกสารที่ส่งข้อสอบหลักแล้ว 1 ครั้ง · ก้อน 1 กับ 2 มีข้อสอบ · ก้อนใน wrong_chunks = พลาด"""
    doc = _make_doc()
    _main_round(db, doc, set(wrong_chunks))
    return doc


def _review(doc, chunk=1):
    """กดทบทวน 1 ครั้ง แล้วรันงานจนจบ"""
    view, job_id, ch = rs.start(UID, doc, {"chunk": chunk})
    if job_id:
        rs.run(UID, doc, job_id, ch)
    return job_id


def _entry(db, doc, chunk=1):
    return (_slot(db, doc, "review").get("ranges") or {}).get(str(chunk))


def _code(fn, *args):
    with pytest.raises(rs.ReviewError) as e:
        fn(*args)
    return e.value.code, e.value.status


# ---------------------------------------------------------------- เริ่มงาน (Task 5)

def test_start_only_for_weak_chunk(env):
    db, main, rev = env
    doc = _weak_doc(db)
    assert _code(rs.start, UID, doc, {"chunk": 2}) == ("review_not_allowed", 409)    # ทำได้ดี
    assert _code(rs.start, UID, doc, {"chunk": 3}) == ("review_not_allowed", 409)    # ไม่มีข้อในช่วงนี้
    view, job_id, ch = rs.start(UID, doc, {"chunk": 1})
    assert job_id and ch == 1 and view["job"]["status"] == "running"
    assert view["job"]["chunk"] == 1 and view["job"]["requested"] == 4 and view["job"]["added"] == 0
    assert "jobId" not in view["job"]


def test_start_bad_requests(env):
    db, main, rev = env
    doc = _weak_doc(db)
    for body in ({"chunk": "x"}, {}, [], {"chunk": True}, {"chunk": 0}):
        assert _code(rs.start, UID, doc, body) == ("bad_request", 400)
    assert _code(rs.start, UID, "ไม่มี", {"chunk": 1}) == ("not_found", 404)


def test_start_before_any_submit_rejected(env):
    db, main, rev = env
    doc = _make_doc()
    assert _code(rs.start, UID, doc, {"chunk": 1}) == ("review_not_allowed", 409)


def test_generates_from_one_box_mcq_then_tf_fixed_settings(env):
    db, main, rev = env
    doc = _weak_doc(db)
    _review(doc, 1)
    assert len(rev.calls) == 2
    for call, qtype in zip(rev.calls, ("mcq", "tf")):
        r = call.req
        assert (r.type, r.count, r.mode, r.difficulty, r.choices) == (qtype, 2, "source", "medium", 4)
        assert len(call.boxes) == 1 and call.boxes[0]["no"] == 1
        assert call.boxes[0]["text"].startswith("[หน้า 1]")


def test_job_step_reports_mcq_then_tf(env):
    db, main, rev = env
    doc = _weak_doc(db)
    seen = []
    rev.during = lambda inp: seen.append(rs.get(UID, doc)["job"]["step"])
    _review(doc, 1)
    assert seen == ["mcq", "tf"]                       # ขั้นของตัวออกข้อ ("topics") ไม่ทับ
    assert rs.get(UID, doc)["job"]["step"] is None


def test_existing_includes_main_and_review_and_new_mcq(env):
    db, main, rev = env
    doc = _weak_doc(db, wrong_chunks=(1, 2))
    _review(doc, 1)
    _review(doc, 2)
    main_qs = [q["question"] for q in _slot(db, doc, "quiz")["questions"]]
    first_review = [q["question"] for q in _entry(db, doc, 1)["questions"]]
    second_mcq = [q["question"] for q in _entry(db, doc, 2)["questions"] if q["type"] == "mcq"]
    e1 = [q["question"] for q in rev.calls[2].existing]
    e2 = [q["question"] for q in rev.calls[3].existing]
    assert sorted(e1) == sorted(main_qs + first_review)
    assert sorted(e2) == sorted(e1 + second_mcq)


def test_entry_created_with_four_questions(env):
    db, main, rev = env
    doc = _weak_doc(db)
    _review(doc, 1)
    e = _entry(db, doc, 1)
    assert (e["chunk"], e["label"], e["requested"], e["got"]) == (1, "หน้า 1-6", 4, 4)
    assert (e["difficulty"], e["choices"], e["status"], e["firstTryCorrect"]) == ("medium", 4, "open", None)
    assert e["createdAt"] is not None and e["finishedAt"] is None
    assert [q["type"] for q in e["questions"]] == ["mcq", "mcq", "tf", "tf"]
    for q in e["questions"]:
        assert q["tries"] == [] and q["draft"] is None and q["sourceChunk"] == 1
        assert q["qid"] and q["explain"] == "อธิบาย"
    assert len({q["qid"] for q in e["questions"]}) == 4
    job = rs.get(UID, doc)["job"]
    assert job["status"] == "done" and job["added"] == 4
    # ข้อสอบหลักไม่ถูกแตะ (ไม่นับรวมเพดาน 30 ข้อ)
    assert len(_slot(db, doc, "quiz")["questions"]) == 4


def test_public_view_hides_job_id_and_source(env):
    db, main, rev = env
    doc = _weak_doc(db)
    assert rs.get(UID, doc) == {"job": None, "ranges": {}}
    _review(doc, 1)
    out = rs.get(UID, doc)
    assert "jobId" not in out["job"]
    q = out["ranges"]["1"]["questions"][0]
    assert set(q) == {"qid", "type", "question", "choices", "answer", "explain", "draft", "tries"}


def test_partial_three_of_four(env):
    db, main, rev = env
    doc = _weak_doc(db)
    rev.give = {"tf": 1}
    _review(doc, 1)
    e = _entry(db, doc, 1)
    assert e["got"] == 3 and e["requested"] == 4
    assert rs.get(UID, doc)["job"]["added"] == 3


def test_zero_questions_fails_and_keeps_right(env):
    db, main, rev = env
    doc = _weak_doc(db)
    rev.give = {"mcq": 0, "tf": 0}
    _review(doc, 1)
    job = rs.get(UID, doc)["job"]
    assert job["status"] == "error" and job["errorCode"] == "no_new_questions"
    assert _entry(db, doc, 1) is None
    rev.ai_errors = 1                                  # AI ล่มทุกครั้ง
    _review(doc, 1)
    assert rs.get(UID, doc)["job"]["errorCode"] == "ai_failed"
    rev.give, rev.ai_errors = {}, 0                    # สิทธิ์ยังอยู่ กดใหม่ได้
    assert _review(doc, 1)
    assert _entry(db, doc, 1)["got"] == 4


def test_second_press_same_chunk_rejected(env):
    db, main, rev = env
    doc = _weak_doc(db, wrong_chunks=(1, 2))
    view, job_id, ch = rs.start(UID, doc, {"chunk": 1})
    view2, job_id2, _ = rs.start(UID, doc, {"chunk": 1})      # แท็บที่ 2 ระหว่างงานยังรัน
    assert job_id2 is None and view2["job"]["status"] == "running"
    view3, job_id3, _ = rs.start(UID, doc, {"chunk": 2})      # ช่วงอื่นก็ต้องรอ (ทีละงานต่อเล่ม)
    assert job_id3 is None and view3["job"]["chunk"] == 1
    rs.run(UID, doc, job_id, ch)
    assert _code(rs.start, UID, doc, {"chunk": 1}) == ("review_not_allowed", 409)
    assert len(rev.calls) == 2


def test_close_does_not_overwrite_existing_entry(env):
    db, main, rev = env
    doc = _weak_doc(db)
    view, job_id, ch = rs.start(UID, doc, {"chunk": 1})
    ref = _cover_ref(db, doc).collection("slots").document("review")
    ref.update({"ranges": {"1": {"chunk": 1, "marker": "เดิม"}}})
    rs.run(UID, doc, job_id, ch)
    assert _entry(db, doc, 1) == {"chunk": 1, "marker": "เดิม"}
    job = rs.get(UID, doc)["job"]
    assert job["status"] == "done" and job["added"] == 0


def test_chunk_without_topics_still_works(env):
    db, main, rev = env
    doc = _weak_doc(db, wrong_chunks=(1, 2))
    dd.save_chunk_topics(UID, doc, 2, {"items": ["ก", "ข", "ค", "ง", "จ"], "used": []})
    _review(doc, 1)                                    # ก้อน 1 ไม่มีหัวข้อ (topics = None)
    _review(doc, 2)
    e1, e2 = _entry(db, doc, 1), _entry(db, doc, 2)
    assert (e1["topics"], e1["moreTopics"]) == ([], False)
    assert (e2["topics"], e2["moreTopics"]) == (["ก", "ข", "ค"], True)


def test_chunk_good_in_new_round_rejected(env):
    db, main, rev = env
    doc = _weak_doc(db)
    dq.retake(UID, doc)
    _main_round(db, doc, set())                        # รอบ 2 ถูกหมด ก้อน 1 กลายเป็น "ทำได้ดี"
    assert _code(rs.start, UID, doc, {"chunk": 1}) == ("review_not_allowed", 409)


# ---------------------------------------------------------------- ตอบ / ตรวจ / ตอบใหม่ (Task 6)

def _qs(db, doc, chunk=1):
    return _entry(db, doc, chunk)["questions"]


def _drafts(db, doc, chunk=1, wrong=()):
    """บันทึกคำตอบทุกข้อ · ลำดับข้อใน wrong ตอบผิด ที่เหลือตอบถูก"""
    qs = _qs(db, doc, chunk)
    rs.save_draft(UID, doc, chunk, {q["qid"]: (_wrong(q) if i in wrong else q["answer"])
                                    for i, q in enumerate(qs)})
    return qs


def _reviewed(db, wrong_chunks=(1,)):
    doc = _weak_doc(db, wrong_chunks=wrong_chunks)
    _review(doc, 1)
    return doc


def test_draft_save_clear_and_lock(env):
    db, main, rev = env
    doc = _reviewed(db)
    q = _qs(db, doc)[0]
    rs.save_draft(UID, doc, 1, {q["qid"]: "ข"})
    assert _qs(db, doc)[0]["draft"] == "ข"
    rs.save_draft(UID, doc, 1, {q["qid"]: None})
    assert _qs(db, doc)[0]["draft"] is None
    assert _code(rs.save_draft, UID, doc, 1, {q["qid"]: "ซ"}) == ("bad_answer", 400)
    assert _code(rs.save_draft, UID, doc, 1, {_qs(db, doc)[2]["qid"]: "ก"}) == ("bad_answer", 400)  # ถูก/ผิด
    assert _code(rs.save_draft, UID, doc, 1, {"ไม่มี": "ก"}) == ("unknown_question", 404)
    assert _code(rs.save_draft, UID, doc, 2, {q["qid"]: "ก"}) == ("not_found", 404)
    assert _code(rs.save_draft, UID, doc, 1, {}) == ("bad_request", 400)
    _drafts(db, doc)
    rs.check(UID, doc, 1)
    assert _code(rs.save_draft, UID, doc, 1, {q["qid"]: "ข"}) == ("question_locked", 409)


def test_check_requires_all_drafts(env):
    db, main, rev = env
    doc = _reviewed(db)
    qs = _qs(db, doc)
    rs.save_draft(UID, doc, 1, {q["qid"]: q["answer"] for q in qs[:3]})
    before = _entry(db, doc, 1)
    assert _code(rs.check, UID, doc, 1) == ("incomplete", 400)
    assert _entry(db, doc, 1) == before


def test_check_moves_drafts_and_counts_first_try(env):
    db, main, rev = env
    doc = _reviewed(db)
    qs = _drafts(db, doc, wrong={0})                   # ปรนัยข้อแรกผิด
    out = rs.check(UID, doc, 1)
    assert out["firstTryCorrect"] == 3 and out["status"] == "open"
    e = _entry(db, doc, 1)
    assert e["firstTryCorrect"] == 3 and e["status"] == "open" and e["finishedAt"] is None
    for q, old in zip(e["questions"], qs):
        assert q["draft"] is None and len(q["tries"]) == 1
    assert e["questions"][0]["tries"] == [_wrong(qs[0])]
    assert set(out["questions"][0]) == {"qid", "type", "question", "choices", "answer", "explain",
                                        "draft", "tries"}
    assert _code(rs.check, UID, doc, 1) == ("already_checked", 409)


def test_retry_rules(env):
    db, main, rev = env
    doc = _reviewed(db)
    qs = _drafts(db, doc, wrong={0, 2})               # ปรนัยข้อแรกผิด · ถูก/ผิดข้อแรกผิด
    assert _code(rs.retry, UID, doc, 1, qs[0]["qid"], "ข") == ("retry_not_allowed", 409)   # ยังไม่ตรวจ
    rs.check(UID, doc, 1)
    mcq = qs[0]
    first_wrong = _wrong(mcq)
    assert _code(rs.retry, UID, doc, 1, mcq["qid"], first_wrong) == ("retry_not_allowed", 409)  # ตัวเดิม
    other_wrong = next(x for x in S.LETTERS[:4] if x not in (mcq["answer"], first_wrong))
    out = rs.retry(UID, doc, 1, mcq["qid"], other_wrong)
    assert out["questions"][0]["tries"] == [first_wrong, other_wrong] and out["status"] == "open"
    assert _code(rs.retry, UID, doc, 1, qs[2]["qid"], "true") == ("retry_not_allowed", 409)   # ถูก/ผิด
    assert _code(rs.retry, UID, doc, 1, qs[1]["qid"], "ข") == ("retry_not_allowed", 409)      # ถูกแล้ว
    assert _code(rs.retry, UID, doc, 1, mcq["qid"], "ซ") == ("bad_answer", 400)
    assert _code(rs.retry, UID, doc, 1, "ไม่มี", "ก") == ("unknown_question", 404)
    out = rs.retry(UID, doc, 1, mcq["qid"], mcq["answer"])
    assert out["status"] == "done" and out["firstTryCorrect"] == 2   # คะแนนครั้งแรกไม่เปลี่ยน
    assert _code(rs.retry, UID, doc, 1, mcq["qid"], "ง") == ("retry_not_allowed", 409)        # จบแล้ว


def test_done_when_all_mcq_right_and_updates_cover(env):
    db, main, rev = env
    doc = _reviewed(db, wrong_chunks=(1, 2))
    assert dd.get_cover(UID, doc)["reviewPending"] == 2
    qs = _drafts(db, doc, wrong={0})
    rs.check(UID, doc, 1)
    assert dd.get_cover(UID, doc)["reviewPending"] == 2             # ยังไม่จบ
    out = rs.retry(UID, doc, 1, qs[0]["qid"], qs[0]["answer"])
    e = _entry(db, doc, 1)
    assert out["status"] == e["status"] == "done" and e["finishedAt"] is not None
    assert dd.get_cover(UID, doc)["reviewPending"] == 1


def test_tf_wrong_still_finishes(env):
    db, main, rev = env
    doc = _reviewed(db)
    _drafts(db, doc, wrong={2, 3})                    # ถูก/ผิดผิดทั้งคู่ ปรนัยถูกหมด
    out = rs.check(UID, doc, 1)
    assert out["status"] == "done" and out["firstTryCorrect"] == 2
    assert dd.get_cover(UID, doc)["reviewPending"] == 0


def test_main_job_after_review_done_keeps_pending(env):
    db, main, rev = env
    doc = _reviewed(db, wrong_chunks=(1, 2))
    _drafts(db, doc)
    rs.check(UID, doc, 1)
    assert dd.get_cover(UID, doc)["reviewPending"] == 1
    view, job_id, req = dq.start(UID, doc, {"type": "tf", "count": 2})   # งานหลักเขียน quizStats ทับทั้งก้อน
    dq.run(UID, doc, job_id, req)
    assert dd.get_cover(UID, doc)["reviewPending"] == 1
    assert len(_slot(db, doc, "quiz")["questions"]) == 6


def test_new_round_recounts_pending_with_done_reviews(env):
    """ส่งรอบใหม่แล้วช่วงที่ทบทวนเสร็จยังพลาดอยู่ = ไม่นับเป็นรอทบทวน (ทบทวนได้ครั้งเดียว)"""
    db, main, rev = env
    doc = _reviewed(db, wrong_chunks=(1, 2))
    _drafts(db, doc)
    rs.check(UID, doc, 1)
    dq.retake(UID, doc)
    _main_round(db, doc, {1, 2})
    assert dd.get_cover(UID, doc)["reviewPending"] == 1


# ---------------------------------------------------------------- API (Task 7)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.shared.security import get_current_user  # noqa: E402


@pytest.fixture
def client(env):
    app.dependency_overrides[get_current_user] = lambda: UID
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


def test_review_api_round_trip(env, client):
    db, main, rev = env
    doc = _weak_doc(db)
    r = client.get(f"/documents/{doc}/review")
    assert r.status_code == 200 and r.json() == {"job": None, "ranges": {}}

    r = client.post(f"/documents/{doc}/review/jobs", json={"chunk": 1})
    assert r.status_code == 200 and r.json()["job"]["status"] == "running"
    body = client.get(f"/documents/{doc}/review").json()          # งานเบื้องหลังรันจบแล้วใน TestClient
    assert body["job"]["status"] == "done" and body["job"]["chunk"] == 1 and "jobId" not in body["job"]
    entry = body["ranges"]["1"]
    assert entry["got"] == 4 and len(entry["questions"]) == 4 and entry["label"] == "หน้า 1-6"
    assert "sourceChunk" not in entry["questions"][0]

    answers = {q["qid"]: q["answer"] for q in entry["questions"]}
    r = client.patch(f"/documents/{doc}/review/1/draft", json=answers)
    assert r.status_code == 200 and r.json() == {"ok": True}
    r = client.post(f"/documents/{doc}/review/1/check")
    assert r.status_code == 200
    out = r.json()
    assert out["status"] == "done" and out["firstTryCorrect"] == 4 and out["finishedAt"]
    assert dd.get_cover(UID, doc)["reviewPending"] == 0


def test_review_api_retry(env, client):
    db, main, rev = env
    doc = _weak_doc(db)
    client.post(f"/documents/{doc}/review/jobs", json={"chunk": 1})
    qs = client.get(f"/documents/{doc}/review").json()["ranges"]["1"]["questions"]
    answers = {q["qid"]: q["answer"] for q in qs}
    answers[qs[0]["qid"]] = _wrong(qs[0])
    client.patch(f"/documents/{doc}/review/1/draft", json=answers)
    assert client.post(f"/documents/{doc}/review/1/check").json()["status"] == "open"
    r = client.post(f"/documents/{doc}/review/1/retry", json={"qid": qs[0]["qid"], "answer": qs[0]["answer"]})
    assert r.status_code == 200 and r.json()["status"] == "done" and r.json()["firstTryCorrect"] == 3


def test_review_api_errors(env, client):
    db, main, rev = env
    doc = _weak_doc(db)
    r = client.get("/documents/ไม่มี/review")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"
    r = client.post(f"/documents/{doc}/review/jobs", json={"chunk": "x"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
    r = client.post(f"/documents/{doc}/review/jobs", json={"chunk": 2})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "review_not_allowed"
    r = client.post(f"/documents/{doc}/review/1/check")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"
    client.post(f"/documents/{doc}/review/jobs", json={"chunk": 1})
    r = client.post(f"/documents/{doc}/review/1/check")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "incomplete"
    r = client.post(f"/documents/{doc}/review/1/retry", json={"qid": 5})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
    r = client.patch(f"/documents/{doc}/review/1/draft", json=["ก"])
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
