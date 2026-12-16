"""เทสต์ข้อสอบแบบใหม่: ช่อง slots/quiz + API /documents/{docId}/quiz (app/quiz/doc_quiz.py · รอบ ง1)
Firestore ปลอม · ตัวออกข้อปลอม (ตัวจริงเทสต์ใน test_quiz_generator.py) · ไม่เสียเงิน

กติกา (ไฟล์ไอเดีย 03 + 01-db-design §6.6 + 02 §6.2):
- ออกข้อ = งานเบื้องหลัง ทีละงานต่อเอกสาร · job มี requested / added
- เพดาน 15 ข้อต่อชนิด 30 ข้อต่อเอกสาร (เกิน = quota_full ไม่เริ่มงาน)
- สลับตัวเลือกที่หลังบ้าน ผลที่เก็บ = ผลที่จอแสดง · ไม่ส่ง base / sourceChunk / sourcePages ให้หน้าเว็บ
- เก็บทุกครั้งที่ส่ง · ล็อกรายข้อ · ขอข้อเพิ่มแล้วคะแนนเดิมไม่หาย (บั๊ก 5) · ทำใหม่ไม่ลบผลส่งเดิม
"""
import pytest
from fastapi.testclient import TestClient

import app.chunking.topic_chunker as tc
import app.db.documents as dd
import app.jobs.job_service as js
import app.quiz.doc_quiz as dq
from app.main import app
from app.quiz import shuffle as S
from app.quiz.models import GenOutput
from app.shared.security import get_current_user
from tests.fake_firestore import FakeFirestore, fake_transactional

UID = "test-user"


def _pdf_text(n_pages, chars_per_page=1200):
    return "\n\n".join(f"[หน้า {i}]\n" + (f"p{i} " + "ก" * chars_per_page)[:chars_per_page]
                       for i in range(1, n_pages + 1))


def _make_doc():
    text = _pdf_text(20)
    plan = tc.plan_chunks(text, "pdf", ask_ai=lambda p: "1-6, 7-14, 15-20")
    rec = dd.build_records(file_name="เล่ม.pdf", source_type="pdf", text=text, plan=plan)
    return dd.create_document(UID, rec)


class FakeGen:
    """ตัวออกข้อปลอม: ให้ข้อตามที่ขอ (หรือ give ข้อ) เฉลย ก ทุกข้อก่อนสลับ"""

    def __init__(self):
        self.calls = []
        self.give = None          # None = ตามที่ขอ
        self.ai_calls = 1
        self.ai_errors = 0
        self.during = None        # ฟังก์ชันที่รันระหว่างออกข้อ (จำลองผู้ใช้กดตอบระหว่างรอ)
        self.n = 0

    def __call__(self, inp):
        self.calls.append(inp)
        if self.during:
            self.during()
        req = inp.req
        k = req.count if self.give is None else self.give
        items = []
        for _ in range(k):
            self.n += 1
            if req.type == "mcq":
                q = {"type": "mcq", "question": f"คำถามที่ {self.n}",
                     "choices": [f"ถูก {self.n}"] + [f"ผิด {self.n}-{j}" for j in range(req.choices - 1)],
                     "answer": "ก", "explain": "อธิบาย"}
            else:
                q = {"type": "tf", "question": f"ข้อความที่ {self.n}", "choices": None,
                     "answer": "true", "explain": "อธิบาย"}
            items.append({**q, "sourceChunk": 1, "sourcePages": "1-6",
                          "base": {"question": "ข้อต้นฉบับ", "choices": None, "answer": "true"}})
        return GenOutput(items=items, ai_calls=self.ai_calls, ai_errors=self.ai_errors)


@pytest.fixture
def env(monkeypatch):
    db = FakeFirestore()
    gen = FakeGen()
    monkeypatch.setattr(dd, "_get_db", lambda: db)
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    monkeypatch.setattr(dq, "_generate", gen)
    return db, gen


def _make(doc, **body):
    """กดสร้าง 1 ครั้ง แล้วรันงานเบื้องหลังจนจบ"""
    req = {"type": "mcq", "mode": "source", "difficulty": "medium", "choices": 4, "count": 5, **body}
    view, job_id, parsed = dq.start(UID, doc, req)
    if job_id:
        dq.run(UID, doc, job_id, parsed)
    return view, job_id


def _slot(db, doc):
    return db.collection("users").document(UID).collection("documents").document(doc) \
        .collection("slots").document("quiz").get().to_dict()


def _answer_all(doc, right=True):
    qs = dq.get(UID, doc)["questions"]
    ans = {}
    for q in qs:
        if q["lockedAt"] is None:
            if q["type"] == "mcq":
                wrong = next(x for x in S.LETTERS[:len(q["choices"])] if x != q["answer"])
                ans[q["qid"]] = q["answer"] if right else wrong
            else:
                ans[q["qid"]] = q["answer"] if right else ("false" if q["answer"] == "true" else "true")
    dq.save_answers(UID, doc, ans)
    return ans


# ---------------------------------------------------------------- ออกข้อ

def test_make_quiz_runs_job_and_appends_questions(env):
    db, gen = env
    doc = _make_doc()
    view, job_id = _make(doc, count=5)
    assert job_id and view["job"]["status"] == "running"
    assert view["job"]["requested"] == 5 and view["job"]["added"] == 0

    out = dq.get(UID, doc)
    assert out["job"]["status"] == "done" and out["job"]["added"] == 5
    assert out["job"]["type"] == "mcq" and out["job"]["difficulty"] == "medium"
    assert len(out["questions"]) == 5
    q = out["questions"][0]
    assert q["mode"] == "source" and q["difficulty"] == "medium"
    assert q["userAnswer"] is None and q["lockedAt"] is None
    cover = dd.get_cover(UID, doc)
    assert cover["quizStats"]["questionCount"] == 5 and cover["status"] == "active"
    # ตัวออกข้อได้กล่องก้อนครบ + ข้อเดิมทั้งหมด
    assert len(gen.calls[0].boxes) == 3 and gen.calls[0].existing == []


def test_second_press_appends_and_generator_sees_old_questions(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=5)
    _make(doc, type="tf", count=3)
    out = dq.get(UID, doc)
    assert [q["type"] for q in out["questions"]] == ["mcq"] * 5 + ["tf"] * 3
    assert len(gen.calls[1].existing) == 5          # กันซ้ำใช้ข้อเก่าทุกข้อของเอกสาร
    assert len({q["qid"] for q in out["questions"]}) == 8


def test_stored_key_equals_screen_and_hidden_fields_not_sent(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=15, choices=6)
    stored = _slot(db, doc)["questions"]
    shown = dq.get(UID, doc)["questions"]
    for s, v in zip(stored, shown):
        assert (s["qid"], s["choices"], s["answer"]) == (v["qid"], v["choices"], v["answer"])
        assert S.correct_text(s).startswith("ถูก ")       # เฉลยยังชี้ตัวที่ถูกหลังสลับ
        assert s["sourceChunk"] == 1 and s["sourcePages"] == "1-6" and s["base"]
        assert not {"base", "sourceChunk", "sourcePages"} & set(v)
    assert {s["answer"] for s in stored} != {"ก"}               # สลับจริง


def test_only_one_job_per_document(env):
    db, gen = env
    doc = _make_doc()
    view1, job1, req = dq.start(UID, doc, {"type": "mcq", "count": 5})
    view2, job2, _ = dq.start(UID, doc, {"type": "tf", "count": 5})
    assert job1 and job2 is None and view2["job"]["type"] == "mcq"
    dq.run(UID, doc, job1, req)
    assert len(dq.get(UID, doc)["questions"]) == 5


def test_answers_chosen_during_job_are_kept(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=2)
    first = dq.get(UID, doc)["questions"][0]
    gen.during = lambda: dq.save_answers(UID, doc, {first["qid"]: first["answer"]})
    _make(doc, count=2)
    qs = dq.get(UID, doc)["questions"]
    assert len(qs) == 4 and qs[0]["userAnswer"] == first["answer"]


# ---------------------------------------------------------------- เพดาน

def test_quota_per_type_15(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=10)
    with pytest.raises(dq.QuizError) as e:
        dq.start(UID, doc, {"type": "mcq", "count": 6})
    assert e.value.code == "quota_full" and "อีก 5 ข้อ" in e.value.message
    _make(doc, count=5)
    with pytest.raises(dq.QuizError):
        dq.start(UID, doc, {"type": "mcq", "count": 1})
    _make(doc, type="tf", count=15)                     # อีกชนิดยังได้เต็ม
    assert len(dq.get(UID, doc)["questions"]) == 30
    with pytest.raises(dq.QuizError):                   # ครบ 30 ต่อเอกสาร
        dq.start(UID, doc, {"type": "tf", "count": 1})


def test_generator_extra_items_are_trimmed_to_room(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=12)
    gen.give = 9                                         # ตัวออกข้อให้เกินที่เหลือ
    _make(doc, count=3)
    out = dq.get(UID, doc)
    assert len(out["questions"]) == 15 and out["job"]["added"] == 3


def test_fewer_than_requested_shows_added(env):
    db, gen = env
    doc = _make_doc()
    gen.give = 3
    _make(doc, count=10)
    job = dq.get(UID, doc)["job"]
    assert job["status"] == "done" and job["requested"] == 10 and job["added"] == 3


def test_no_new_questions_is_an_error(env):
    db, gen = env
    doc = _make_doc()
    gen.give = 0
    _make(doc, count=5)
    job = dq.get(UID, doc)["job"]
    assert job["status"] == "error" and job["errorCode"] == "no_new_questions"
    gen.ai_errors = 1
    _make(doc, count=5)
    assert dq.get(UID, doc)["job"]["errorCode"] == "ai_failed"


def test_bad_requests(env):
    db, gen = env
    doc = _make_doc()
    for body in ({"type": "essay"}, {"type": "mcq", "mode": "x"}, {"type": "mcq", "difficulty": "x"},
                 {"type": "mcq", "count": 0}, {"type": "mcq", "count": 16}, {"type": "mcq", "choices": 7},
                 {"type": "mcq", "count": "ห้า"}):
        with pytest.raises(dq.QuizError) as e:
            dq.start(UID, doc, body)
        assert e.value.code == "bad_request"
    with pytest.raises(dq.QuizError) as e:
        dq.start(UID, "ไม่มี", {"type": "mcq"})
    assert e.value.code == "not_found"


# ---------------------------------------------------------------- ตอบ / ส่ง / ทำใหม่

def test_save_answers_rules(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=2)
    _make(doc, type="tf", count=1)
    mcq, _, tf = dq.get(UID, doc)["questions"]
    dq.save_answers(UID, doc, {mcq["qid"]: "ข", tf["qid"]: "จริง"})
    qs = dq.get(UID, doc)["questions"]
    assert qs[0]["userAnswer"] == "ข" and qs[2]["userAnswer"] == "true"
    dq.save_answers(UID, doc, {mcq["qid"]: None})
    assert dq.get(UID, doc)["questions"][0]["userAnswer"] is None
    for body, code in (({mcq["qid"]: "จ"}, "bad_answer"), ({"nope": "ก"}, "unknown_question"),
                       ({}, "bad_request")):
        with pytest.raises(dq.QuizError) as e:
            dq.save_answers(UID, doc, body)
        assert e.value.code == code


def test_submit_scores_locks_and_keeps_every_submit(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=4)
    with pytest.raises(dq.QuizError) as e:
        dq.submit(UID, doc)
    assert e.value.code == "incomplete"
    _answer_all(doc, right=True)
    assert dq.submit(UID, doc) == {"no": 1, "score": 4, "total": 4}
    qs = dq.get(UID, doc)["questions"]
    assert all(q["lockedAt"] == 1 for q in qs)
    with pytest.raises(dq.QuizError) as e:
        dq.save_answers(UID, doc, {qs[0]["qid"]: qs[0]["answer"]})
    assert e.value.code == "question_locked"
    with pytest.raises(dq.QuizError) as e:
        dq.submit(UID, doc)
    assert e.value.code == "nothing_to_submit"

    # ขอข้อเพิ่ม: ข้อเดิมยังล็อก คำตอบเดิมไม่หาย · ส่งรอบสองตอบแค่ข้อใหม่ คิดคะแนนทุกข้อ (บั๊ก 5)
    _make(doc, type="tf", count=2)
    _answer_all(doc, right=False)
    assert dq.submit(UID, doc) == {"no": 2, "score": 4, "total": 6}
    out = dq.get(UID, doc)
    assert [q["lockedAt"] for q in out["questions"]] == [1, 1, 1, 1, 2, 2]
    assert [s["score"] for s in out["submits"]] == [4, 4]
    assert len(out["submits"][1]["answers"]) == 6
    cover = dd.get_cover(UID, doc)
    assert cover["quizStats"] == {"questionCount": 6, "submitCount": 2, "lastScore": 4, "lastTotal": 6,
                                  "lastFull": {"no": 1, "score": 4, "total": 4}, "prevFull": None}


def test_retake_clears_answers_but_keeps_submits(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=3)
    _answer_all(doc)
    dq.submit(UID, doc)
    out = dq.retake(UID, doc)
    assert all(q["userAnswer"] is None and q["lockedAt"] is None for q in out["questions"])
    assert len(out["submits"]) == 1
    _answer_all(doc, right=False)
    assert dq.submit(UID, doc) == {"no": 2, "score": 0, "total": 3}
    assert len(gen.calls) == 1                          # ทำใหม่ไม่เรียก AI


def test_submit_limit(env, monkeypatch):
    db, gen = env
    monkeypatch.setattr(dq, "SUBMIT_MAX", 2)
    doc = _make_doc()
    _make(doc, count=1)
    for _ in range(2):
        _answer_all(doc)
        dq.submit(UID, doc)
        dq.retake(UID, doc)
    _answer_all(doc)
    with pytest.raises(dq.QuizError) as e:
        dq.submit(UID, doc)
    assert e.value.code == "submit_limit"


# ---------------------------------------------------------------- ป้ายรอบ + ผลวิเคราะห์ (05-plan07 ข้อ 4, 6.1)

def _cover_ref(db, doc):
    return db.collection("users").document(UID).collection("documents").document(doc)


def _full_add_full(doc):
    """ส่งทั้งชุด 4 ข้อ → ขอเพิ่ม 2 แล้วส่ง → ทำใหม่แล้วส่งทั้งชุด · คืนผลของ submit() ทั้ง 3 ครั้ง"""
    _make(doc, count=4)
    _answer_all(doc)
    r1 = dq.submit(UID, doc)
    _make(doc, type="tf", count=2)
    _answer_all(doc, right=False)
    r2 = dq.submit(UID, doc)
    dq.retake(UID, doc)
    _answer_all(doc)
    r3 = dq.submit(UID, doc)
    return [r1, r2, r3]


def test_submit_kind_full_add_full_after_retake(env):
    doc = _make_doc()
    results = _full_add_full(doc)
    subs = dq.get(UID, doc)["submits"]
    assert [(s["kind"], s["added"]) for s in subs] == [("full", 4), ("add", 2), ("full", 6)]
    assert [(s["score"], s["total"]) for s in subs] == [(r["score"], r["total"]) for r in results]


def test_last_full_prev_full_shift(env):
    doc = _make_doc()
    _full_add_full(doc)
    stats = dd.get_cover(UID, doc)["quizStats"]
    assert stats["lastFull"] == {"no": 3, "score": 6, "total": 6}
    assert stats["prevFull"] == {"no": 1, "score": 4, "total": 4}


def test_submit_stores_analysis_and_review_pending(env):
    doc = _make_doc()
    _make(doc, count=3)
    _answer_all(doc, right=False)
    dq.submit(UID, doc)
    a = dq.get(UID, doc)["analysis"]
    assert a["round"] == 1 and a["weakCount"] == 1
    assert a["ranges"][0]["status"] == "weak" and a["ranges"][0]["wrong"] == 3
    assert a["ranges"][0]["label"].startswith("หน้า ")
    assert dd.get_cover(UID, doc)["reviewPending"] == 1


def test_analysis_survives_retake_midway(env):
    doc = _make_doc()
    _make(doc, count=3)
    _answer_all(doc, right=False)
    dq.submit(UID, doc)
    dq.retake(UID, doc)
    a = dq.get(UID, doc)["analysis"]
    assert a["round"] == 1 and a["weakCount"] == 1


def test_get_backfills_old_document(env):
    db, gen = env
    doc = _make_doc()
    _make(doc, count=2)
    _answer_all(doc, right=False)
    dq.submit(UID, doc)
    # ทำให้เป็นข้อมูลแบบเก่า: การส่งไม่มี kind/added · ไม่มี analysis · ปกไม่มี reviewPending
    slot_ref = _cover_ref(db, doc).collection("slots").document("quiz")
    data = slot_ref.get().to_dict()
    data.pop("analysis", None)
    data["submits"] = [{k: v for k, v in s.items() if k not in ("kind", "added")} for s in data["submits"]]
    slot_ref.set(data)
    cover = dd.get_cover(UID, doc)
    cover.pop("reviewPending", None)
    _cover_ref(db, doc).set(cover)

    out = dq.get(UID, doc)
    assert out["analysis"]["round"] == 1 and out["analysis"]["weakCount"] == 1
    assert out["submits"][0].get("kind") is None
    assert dd.get_cover(UID, doc)["reviewPending"] == 1
    assert "analysis" in _slot(db, doc)                 # เขียนเก็บแล้ว ไม่ต้องคิดใหม่ทุกครั้ง


def test_job_append_keeps_review_pending(env):
    doc = _make_doc()
    _make(doc, count=3)
    _answer_all(doc, right=False)
    dq.submit(UID, doc)
    assert dd.get_cover(UID, doc)["reviewPending"] == 1
    _make(doc, type="tf", count=2)                       # งานออกข้อเขียน quizStats ทับทั้งก้อน
    assert dd.get_cover(UID, doc)["reviewPending"] == 1


# ---------------------------------------------------------------- API

@pytest.fixture
def client(env):
    app.dependency_overrides[get_current_user] = lambda: UID
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


def test_api_round_trip(env, client):
    db, gen = env
    doc = _make_doc()
    r = client.get(f"/documents/{doc}/quiz")
    assert r.status_code == 200 and r.json() == {"job": None, "questions": [], "submits": [], "analysis": None}

    r = client.post(f"/documents/{doc}/quiz/jobs", json={"type": "mcq", "count": 3, "difficulty": "hard"})
    assert r.status_code == 200 and r.json()["job"]["status"] == "running"
    r = client.get(f"/documents/{doc}/quiz")          # งานเบื้องหลังรันจบแล้วใน TestClient
    body = r.json()
    assert body["job"]["status"] == "done" and body["job"]["added"] == 3 and "jobId" not in body["job"]
    assert len(body["questions"]) == 3 and "base" not in body["questions"][0]

    answers = {q["qid"]: q["answer"] for q in body["questions"]}
    assert client.patch(f"/documents/{doc}/quiz/answers", json=answers).json() == {"ok": True}
    r = client.post(f"/documents/{doc}/quiz/submit")
    assert r.status_code == 200 and r.json() == {"no": 1, "score": 3, "total": 3}
    r = client.post(f"/documents/{doc}/quiz/retake")
    assert r.status_code == 200 and len(r.json()["submits"]) == 1


def test_api_errors(env, client):
    db, gen = env
    doc = _make_doc()
    r = client.get("/documents/ไม่มี/quiz")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"
    r = client.post(f"/documents/{doc}/quiz/jobs", json={"type": "mcq", "count": 16})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
    client.post(f"/documents/{doc}/quiz/jobs", json={"type": "mcq", "count": 15})
    r = client.post(f"/documents/{doc}/quiz/jobs", json={"type": "mcq", "count": 1})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "quota_full"
    r = client.post(f"/documents/{doc}/quiz/submit")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "incomplete"

