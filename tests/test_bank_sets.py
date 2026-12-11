"""คลังข้อสอบแบบใหม่ (app/bank/sets_service.py + /bank/sets + /export/sets · รอบ ฉ)
Firestore ปลอม · ไม่เสียเงิน

พฤติกรรมเดิมที่ต้องคง (01 §9 ข้อ 22 · เทียบ tests/test_bank_service.py ของคลังเดิม):
- กันข้อซ้ำในชุด (โจทย์เหมือน / คล้าย ≥ 0.80) → ไม่เพิ่ม · ชุดอื่นเพิ่มได้ (กันแค่ในชุด)
- เพิ่มข้อใหม่ลงชุดได้ ข้อต่อท้ายชุด
ของใหม่: ลบชุด = ลบข้อ · ลบข้อทีละข้อ · เก็บจากผลสอบด้วย {docId, qid} · ที่มาอยู่ได้แม้ลบเอกสาร
"""
import pytest
from fastapi.testclient import TestClient

import app.chunking.topic_chunker as tc
import app.db.documents as dd
import app.jobs.job_service as js
from app.bank import export
from app.bank import sets_service as sets
from app.documents import document_service as dsvc
from app.main import app
from app.shared.security import get_current_user
from tests import fake_firestore as ff
from tests.fake_firestore import FakeFirestore, fake_transactional

UID = "test-bank"

MCQ = {"type": "mcq", "question": "ข้อใดเป็นแหล่งโปรตีน", "choices": ["ไข่", "ข้าว", "น้ำตาล", "น้ำมัน"],
       "answer": "ก", "explain": "ไข่มีโปรตีน"}


@pytest.fixture
def db(monkeypatch):
    fake = FakeFirestore()
    monkeypatch.setattr(dd, "_get_db", lambda: fake)
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    return fake


@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: UID
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


def _doc_with_quiz(name="สุขศึกษา.pdf"):
    text = "\n\n".join(f"[หน้า {i}]\nเนื้อหา {i} " + "ก" * 500 for i in range(1, 7))
    plan = tc.plan_chunks(text, "pdf", ask_ai=lambda p: "1-3, 4-6")
    doc = dd.create_document(UID, dd.build_records(file_name=name, source_type="pdf", text=text, plan=plan))
    questions = [
        {"qid": "aaaaaaaaa1", "type": "mcq", "question": "อวัยวะใดสร้างน้ำดี",
         "choices": ["ถุงน้ำดี", "ตับ", "ไต", "ม้าม"], "answer": "ข", "explain": "ตับสร้าง",
         "userAnswer": "ข", "lockedAt": 1, "difficulty": "medium", "mode": "source", "base": None,
         "sourceChunk": 1, "sourcePages": "หน้า 1-3"},
        {"qid": "bbbbbbbbb2", "type": "tf", "question": "เพปซินย่อยไขมัน", "choices": None,
         "answer": "false", "explain": "ย่อยโปรตีน", "userAnswer": None, "lockedAt": None,
         "difficulty": "easy", "mode": "applied", "base": {"question": "ต้นฉบับ"},
         "sourceChunk": 2, "sourcePages": "หน้า 4-6"},
    ]
    (dd._doc_ref(dd._get_db(), UID, doc).collection("slots").document("quiz")
     .set({"questions": questions, "submits": []}))
    return doc


def _set_doc(db, set_id):
    return db.collection("users").document(UID).collection("bankSets").document(set_id).get().to_dict()


# ---------------------------------------------------------------- ชุด (B1 B2)

def test_create_set_and_default_title(db):
    s = sets.create_set(UID, "  ทบทวน ม.2 ")
    assert s["title"] == "ทบทวน ม.2" and s["questionCount"] == 0 and s["docCount"] == 0
    assert sets.create_set(UID, None)["title"] == "แบบทดสอบ"      # เท่าทางเดิม
    stored = _set_doc(db, s["setId"])
    assert stored["nextOrder"] == 1 and stored["legacyId"] is None


def test_list_sets_in_creation_order(db):
    a = sets.create_set(UID, "ก")["setId"]
    b = sets.create_set(UID, "ข")["setId"]
    assert [i["setId"] for i in sets.list_sets(UID)["items"]] == [a, b]
    assert "hasQuestion" not in sets.list_sets(UID)["items"][0]


def test_list_sets_failure_is_error_not_empty(db, monkeypatch):
    sets.create_set(UID, "ก")

    def boom(self):
        raise RuntimeError("ล่ม")
        yield  # noqa
    monkeypatch.setattr(ff.Query, "stream", boom)
    with pytest.raises(sets.BankError) as e:
        sets.list_sets(UID)
    assert e.value.code == "list_failed" and e.value.status == 500


def test_rename_set(db):
    s = sets.create_set(UID, "เดิม")
    assert sets.rename_set(UID, s["setId"], "ใหม่")["title"] == "ใหม่"
    for bad, code in (("", "title_empty"), ("ก" * 201, "title_too_long")):
        with pytest.raises(sets.BankError) as e:
            sets.rename_set(UID, s["setId"], bad)
        assert e.value.code == code
    with pytest.raises(sets.BankError) as e:
        sets.rename_set(UID, "ไม่มี", "x")
    assert e.value.code == "set_not_found" and e.value.status == 404


def test_delete_set_deletes_its_questions_only(db):
    a = sets.create_set(UID, "ก")["setId"]
    b = sets.create_set(UID, "ข")["setId"]
    sets.add_question(UID, a, MCQ)
    sets.add_question(UID, b, MCQ)
    assert sets.delete_set(UID, a) == {"ok": True, "setId": a}
    assert db.paths(("users", UID, "bankSets", a)) == []
    assert len(sets.list_questions(UID, b)["items"]) == 1
    with pytest.raises(sets.BankError) as e:
        sets.delete_set(UID, a)
    assert e.value.code == "set_not_found"


# ---------------------------------------------------------------- เพิ่มเอง + กันซ้ำ (B4 · พฤติกรรมเดิม)

def test_add_manual_question_appends_to_set(db):
    s = sets.create_set(UID, "ชุด")["setId"]
    q1 = sets.add_question(UID, s, MCQ)
    q2 = sets.add_question(UID, s, {**MCQ, "question": "พืชสร้างอาหารด้วยกระบวนการใด", "answer": "ข"})
    assert (q1["order"], q2["order"]) == (1, 2)
    assert q1["source"] is None and q1["mode"] is None and q1["choices"] == MCQ["choices"]
    items = sets.list_questions(UID, s)["items"]
    assert [i["qId"] for i in items] == [q1["qId"], q2["qId"]]
    out = sets.list_sets(UID)["items"][0]
    assert out["questionCount"] == 2 and out["manualCount"] == 2 and out["docCount"] == 0


def test_duplicate_in_set_rejected_exact_and_near(db):
    s = sets.create_set(UID, "ชุด")["setId"]
    sets.add_question(UID, s, MCQ)
    for text in (MCQ["question"], "ข้อใดเป็นแหล่งโปรตีน?"):
        with pytest.raises(sets.BankError) as e:
            sets.add_question(UID, s, {**MCQ, "question": text})
        assert e.value.code == "duplicate" and e.value.status == 409
    assert _set_doc(db, s)["questionCount"] == 1
    assert len(sets.list_questions(UID, s)["items"]) == 1


def test_same_question_allowed_in_another_set(db):
    a = sets.create_set(UID, "ก")["setId"]
    b = sets.create_set(UID, "ข")["setId"]
    sets.add_question(UID, a, MCQ)
    sets.add_question(UID, b, MCQ)                       # กันซ้ำแค่ในชุด (เหมือนเดิม)
    assert _set_doc(db, b)["questionCount"] == 1


def test_distinct_question_allowed(db):
    s = sets.create_set(UID, "ชุด")["setId"]
    sets.add_question(UID, s, MCQ)
    sets.add_question(UID, s, {**MCQ, "question": "แรงโน้มถ่วงคืออะไร"})
    assert _set_doc(db, s)["questionCount"] == 2


def test_tf_answer_normalized(db):
    s = sets.create_set(UID, "ชุด")["setId"]
    q = sets.add_question(UID, s, {"type": "tf", "question": "ไข่มีโปรตีน", "answer": "จริง"})
    assert q["answer"] == "true" and q["choices"] is None


@pytest.mark.parametrize("patch,msg", [
    ({"type": "x"}, "ชนิด"),
    ({"question": "  "}, "โจทย์"),
    ({"choices": ["ไข่"]}, "ตัวเลือก"),
    ({"choices": ["1", "2", "3", "4", "5", "6", "7"]}, "ตัวเลือก"),
    ({"choices": ["ไข่", "ข้าว"], "answer": "ค"}, "เฉลย"),
    ({"choices": "ไข่"}, "ตัวเลือก"),
    ({"type": "tf", "answer": "ก"}, "เฉลย"),
])
def test_bad_manual_questions(db, patch, msg):
    s = sets.create_set(UID, "ชุด")["setId"]
    with pytest.raises(sets.BankError) as e:
        sets.add_question(UID, s, {**MCQ, **patch})
    assert e.value.code == "bad_question" and msg in e.value.message
    assert _set_doc(db, s)["questionCount"] == 0


def test_two_choices_allowed(db):
    s = sets.create_set(UID, "ชุด")["setId"]
    q = sets.add_question(UID, s, {**MCQ, "choices": [" ไข่ ", "ข้าว", ""], "answer": "ข"})
    assert q["choices"] == ["ไข่", "ข้าว"]


def test_add_to_missing_set(db):
    with pytest.raises(sets.BankError) as e:
        sets.add_question(UID, "ไม่มี", MCQ)
    assert e.value.code == "set_not_found"


# ---------------------------------------------------------------- เก็บจากผลสอบ (B5)

def test_add_from_quiz_copies_question_as_shown(db):
    doc = _doc_with_quiz()
    s = sets.create_set(UID, "ชุด")["setId"]
    q = sets.add_question(UID, s, {"docId": doc, "qid": "aaaaaaaaa1"})
    assert q["question"] == "อวัยวะใดสร้างน้ำดี"
    assert q["choices"] == ["ถุงน้ำดี", "ตับ", "ไต", "ม้าม"] and q["answer"] == "ข"   # ลำดับที่จอแสดง
    assert q["explain"] == "ตับสร้าง" and q["mode"] == "source"
    assert q["source"] == {"docId": doc, "fileName": "สุขศึกษา.pdf"} and q["sourceDeleted"] is False
    stored = next(iter(db.collection("users").document(UID).collection("bankSets").document(s)
                       .collection("questions").stream())).to_dict()
    assert stored["source"] == {"docId": doc, "fileName": "สุขศึกษา.pdf", "qid": "aaaaaaaaa1",
                                "pages": "หน้า 1-3"}
    assert "userAnswer" not in stored and "lockedAt" not in stored and "sourceChunk" not in stored
    tf = sets.add_question(UID, s, {"docId": doc, "qid": "bbbbbbbbb2"})
    assert tf["answer"] == "false" and tf["mode"] == "applied"
    out = sets.list_sets(UID)["items"][0]
    assert out["questionCount"] == 2 and out["docCount"] == 1 and out["manualCount"] == 0


def test_add_from_quiz_twice_is_duplicate_and_has_question_flag(db):
    doc = _doc_with_quiz()
    a = sets.create_set(UID, "ก")["setId"]
    b = sets.create_set(UID, "ข")["setId"]
    sets.add_question(UID, a, {"docId": doc, "qid": "aaaaaaaaa1"})
    with pytest.raises(sets.BankError) as e:
        sets.add_question(UID, a, {"docId": doc, "qid": "aaaaaaaaa1"})
    assert e.value.code == "duplicate"
    flags = {i["setId"]: i["hasQuestion"] for i in sets.list_sets(UID, doc, "aaaaaaaaa1")["items"]}
    assert flags == {a: True, b: False}
    flags = {i["setId"]: i["hasQuestion"] for i in sets.list_sets(UID, doc, "bbbbbbbbb2")["items"]}
    assert flags == {a: False, b: False}


def test_add_from_quiz_errors(db):
    doc = _doc_with_quiz()
    s = sets.create_set(UID, "ชุด")["setId"]
    for body, code, status in (({"docId": doc, "qid": "ไม่มี"}, "question_not_found", 404),
                               ({"docId": "ไม่มี", "qid": "aaaaaaaaa1"}, "not_found", 404),
                               ({"docId": doc}, "bad_request", 400)):
        with pytest.raises(sets.BankError) as e:
            sets.add_question(UID, s, body)
        assert (e.value.code, e.value.status) == (code, status)


def test_bank_question_survives_document_delete(db):
    doc = _doc_with_quiz()
    s = sets.create_set(UID, "ชุด")["setId"]
    sets.add_question(UID, s, {"docId": doc, "qid": "aaaaaaaaa1"})
    dsvc.delete_document(UID, doc)
    item = sets.list_questions(UID, s)["items"][0]
    assert item["question"] == "อวัยวะใดสร้างน้ำดี"
    assert item["source"]["fileName"] == "สุขศึกษา.pdf" and item["sourceDeleted"] is True


# ---------------------------------------------------------------- แก้ / ลบข้อ (B4 B6)

def test_update_question_keeps_source_and_order(db):
    doc = _doc_with_quiz()
    s = sets.create_set(UID, "ชุด")["setId"]
    q = sets.add_question(UID, s, {"docId": doc, "qid": "aaaaaaaaa1"})
    out = sets.update_question(UID, s, q["qId"], {"type": "mcq", "question": "ตับสร้างอะไร",
                                                 "choices": ["น้ำดี", "อินซูลิน"], "answer": "ก"})
    assert out["question"] == "ตับสร้างอะไร" and out["choices"] == ["น้ำดี", "อินซูลิน"]
    assert out["order"] == 1 and out["source"]["docId"] == doc and out["mode"] == "source"
    with pytest.raises(sets.BankError) as e:
        sets.update_question(UID, s, "ไม่มี", MCQ)
    assert e.value.code == "question_not_found"


def test_delete_question_updates_counts_and_order_continues(db):
    doc = _doc_with_quiz()
    s = sets.create_set(UID, "ชุด")["setId"]
    q1 = sets.add_question(UID, s, {"docId": doc, "qid": "aaaaaaaaa1"})
    q2 = sets.add_question(UID, s, MCQ)
    assert sets.delete_question(UID, s, q1["qId"]) == {"ok": True, "qId": q1["qId"]}
    stored = _set_doc(db, s)
    assert stored["questionCount"] == 1 and stored["docCounts"] == {} and stored["manualCount"] == 1
    q3 = sets.add_question(UID, s, {**MCQ, "question": "แรงโน้มถ่วงคืออะไร"})
    assert q3["order"] == 3                                   # ไม่ใช้ลำดับซ้ำ
    assert [i["qId"] for i in sets.list_questions(UID, s)["items"]] == [q2["qId"], q3["qId"]]
    with pytest.raises(sets.BankError) as e:
        sets.delete_question(UID, s, q1["qId"])
    assert e.value.code == "question_not_found"


# ---------------------------------------------------------------- API + ส่งออก PDF

def test_api_flow_and_error_shape(db, client):
    doc = _doc_with_quiz()
    r = client.post("/bank/sets", json={"title": "ทบทวน"})
    assert r.status_code == 200
    s = r.json()["setId"]
    r = client.post(f"/bank/sets/{s}/questions", json={"docId": doc, "qid": "aaaaaaaaa1"})
    assert r.status_code == 200 and r.json()["order"] == 1
    r = client.post(f"/bank/sets/{s}/questions", json={"docId": doc, "qid": "aaaaaaaaa1"})
    assert r.status_code == 409 and r.json()["detail"] == {"code": "duplicate",
                                                          "message": "ข้อนี้มีอยู่ในชุดนี้แล้ว"}
    r = client.get(f"/bank/sets?docId={doc}&qid=aaaaaaaaa1")
    assert r.json()["items"][0]["hasQuestion"] is True and r.json()["items"][0]["docCount"] == 1
    r = client.get(f"/bank/sets/{s}/questions")
    assert r.status_code == 200 and r.json()["set"]["questionCount"] == 1
    q = r.json()["items"][0]["qId"]
    assert client.patch(f"/bank/sets/{s}", json={"title": "ใหม่"}).json()["title"] == "ใหม่"
    assert client.delete(f"/bank/sets/{s}/questions/{q}").status_code == 200
    assert client.delete(f"/bank/sets/{s}").status_code == 200
    r = client.get(f"/bank/sets/{s}/questions")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "set_not_found"


def test_export_set_pdf_names_and_order(db, client, monkeypatch):
    seen = {}

    def fake_render(title, questions, opts):
        seen["title"], seen["questions"] = title, [q["question"] for q in questions]
        return b"%PDF-fake"
    monkeypatch.setattr(export, "_render_pdf_quiz", fake_render)
    s = sets.create_set(UID, "ทบทวน ม.2")["setId"]
    r = client.post(f"/export/sets/{s}", json={"showAnswers": False})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "set_empty"
    sets.add_question(UID, s, MCQ)
    sets.add_question(UID, s, {**MCQ, "question": "แรงโน้มถ่วงคืออะไร"})
    r = client.post(f"/export/sets/{s}", json={"showAnswers": False})
    assert r.status_code == 200 and r.content == b"%PDF-fake"
    assert seen == {"title": "ทบทวน ม.2", "questions": ["ข้อใดเป็นแหล่งโปรตีน", "แรงโน้มถ่วงคืออะไร"]}
    plain = r.headers["content-disposition"]
    answers = client.post(f"/export/sets/{s}", json={"showAnswers": True}).headers["content-disposition"]
    assert "filename*=UTF-8''%E0%B8%97%E0%B8%9A" in plain          # ชื่อไทยอยู่ใน filename*=
    assert plain != answers and "%28%E0%B9%80%E0%B8%89%E0%B8%A5%E0%B8%A2%29" in answers  # (เฉลย)
    r = client.post("/export/sets/ไม่มี", json={"showAnswers": False})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "set_not_found"


def test_old_export_route_header_unchanged(monkeypatch, client):
    """ทางเดิม /export/quizzes ใช้ตัวช่วยที่แยกออกมา ผลต้องเหมือนเดิมทุกตัวอักษร"""
    monkeypatch.setattr(export, "_render_pdf_quiz", lambda t, q, o: b"%PDF-old")
    data = {"quizzes": [{"id": 3, "title": "Biology Unit 1", "question_ids": [1]}],
            "questions": [{"id": 1, "type": "tf", "question": "x", "answer": "true"}]}
    monkeypatch.setattr(export, "_read_list", lambda uid, kind: data[kind])
    r = client.post("/export/quizzes/3", json={"showAnswers": True})
    assert r.status_code == 200 and r.content == b"%PDF-old"
    assert r.headers["content-disposition"] == (
        "attachment; filename=\"Biology_Unit_1_.pdf\"; "
        "filename*=UTF-8''Biology%20Unit%201%20%28%E0%B9%80%E0%B8%89%E0%B8%A5%E0%B8%A2%29.pdf")
