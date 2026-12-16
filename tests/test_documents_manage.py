"""รายการเอกสาร / เปลี่ยนชื่อ / ลบ / โน้ต (รอบ ฉ · 02 D2 D4 D5 N1)
Firestore ปลอม · ไม่เรียก AI · ไม่เสียเงิน

กติกา (01 §6.7 §7 §9):
- รายการทีละ 30 เรียง updatedAt ใหม่ → เก่า อ่านแค่ช่องเบา · อ่านพัง = error ไม่ใช่รายการว่าง (บั๊ก 4)
- เปลี่ยนชื่อไม่ขยับ updatedAt
- ลบ = ลบทั้งกิ่ง (โน้ตหายด้วย = บั๊ก 3) · ข้อในคลังไม่หาย
- เขียนโน้ตไม่ขยับ updatedAt · draft → active · hasNote บนปก
"""
import datetime

import pytest
from fastapi.testclient import TestClient

import app.chunking.topic_chunker as tc
import app.db.documents as dd
import app.jobs.job_service as js
from app.documents import document_service as svc
from app.history import doc_note
from app.main import app
from app.shared.security import get_current_user
from tests import fake_firestore as ff
from tests.fake_firestore import FakeFirestore, fake_transactional

UID = "test-manage"
OTHER = "test-other"


def _pdf_text(pages=6):
    return "\n\n".join(f"[หน้า {i}]\nเนื้อหาหน้า {i} " + "ก" * 500 for i in range(1, pages + 1))


def _make_doc(uid=UID, name="เล่ม.pdf"):
    text = _pdf_text()
    plan = tc.plan_chunks(text, "pdf", ask_ai=lambda p: "1-3, 4-6")
    rec = dd.build_records(file_name=name, source_type="pdf", text=text, plan=plan)
    return dd.create_document(uid, rec)


def _doc(db, doc_id, uid=UID):
    return db.collection("users").document(uid).collection("documents").document(doc_id)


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


# ---------------------------------------------------------------- รายการ (D2)

def test_list_empty_is_empty_list_not_error(db):
    assert svc.list_documents(UID) == {"items": [], "nextCursor": None}


def test_list_pages_of_30_newest_first_with_cursor(db):
    ids = [_make_doc(name=f"เล่ม {i}.pdf") for i in range(35)]
    # ใช้เล่มแรกสุดล่าสุด → ต้องขึ้นบนสุด (เรียงตาม updatedAt ไม่ใช่ createdAt)
    _doc(db, ids[0]).update({"updatedAt": datetime.datetime.now(datetime.timezone.utc)
                             + datetime.timedelta(days=1)})
    page1 = svc.list_documents(UID)
    assert len(page1["items"]) == 30
    assert page1["items"][0]["docId"] == ids[0]
    assert page1["items"][1]["docId"] == ids[34]
    assert page1["nextCursor"] == page1["items"][-1]["docId"]
    page2 = svc.list_documents(UID, page1["nextCursor"])
    assert len(page2["items"]) == 5 and page2["nextCursor"] is None
    seen = [i["docId"] for i in page1["items"] + page2["items"]]
    assert sorted(seen) == sorted(ids) and len(set(seen)) == 35


def test_list_exactly_30_has_no_next_cursor(db):
    for i in range(30):
        _make_doc(name=f"{i}.pdf")
    out = svc.list_documents(UID)
    assert len(out["items"]) == 30 and out["nextCursor"] is None


def test_list_reads_light_fields_only(db):
    _make_doc()
    items, _ = dd.list_covers(UID, 30, db=db)
    data = items[0][1]
    assert "textHash" not in data and "chunking" not in data and "partCount" not in data
    assert data["fileName"] == "เล่ม.pdf"


def test_list_item_shape_and_defaults(db):
    doc = _make_doc()
    item = svc.list_documents(UID)["items"][0]
    assert item == {
        "docId": doc, "fileName": "เล่ม.pdf", "sourceType": "pdf", "status": "draft",
        "pageCount": 6, "topicCount": 2, "summaryState": "none",
        "quizStats": {"questionCount": 0, "submitCount": 0, "lastScore": None, "lastTotal": None,
                      "lastFull": None, "prevFull": None},
        "qaCount": 0, "hasNote": False,
        "createdAt": item["createdAt"], "updatedAt": item["updatedAt"],
    }
    assert item["updatedAt"] is not None


def test_list_only_own_documents(db):
    _make_doc(uid=OTHER)
    mine = _make_doc()
    assert [i["docId"] for i in svc.list_documents(UID)["items"]] == [mine]


def test_list_read_failure_is_error_not_empty_bug4(db, monkeypatch):
    def boom(self):
        raise RuntimeError("Firestore ล่ม")
        yield  # noqa
    _make_doc()
    monkeypatch.setattr(ff.Query, "stream", boom)
    with pytest.raises(svc.DocError) as e:
        svc.list_documents(UID)
    assert e.value.code == "list_failed" and e.value.status == 500


def test_list_bad_cursor(db):
    _make_doc()
    with pytest.raises(svc.DocError) as e:
        svc.list_documents(UID, "ไม่มีเอกสารนี้")
    assert e.value.code == "bad_cursor" and e.value.status == 400


def test_api_list_and_error(db, client, monkeypatch):
    doc = _make_doc()
    r = client.get("/documents")
    assert r.status_code == 200
    assert [i["docId"] for i in r.json()["items"]] == [doc] and r.json()["nextCursor"] is None

    def boom(self):
        raise RuntimeError("Firestore ล่ม")
        yield  # noqa
    monkeypatch.setattr(ff.Query, "stream", boom)
    r = client.get("/documents")
    assert r.status_code == 500 and r.json()["detail"]["code"] == "list_failed"


# ---------------------------------------------------------------- เปลี่ยนชื่อ (D4)

def test_rename_keeps_updated_at(db):
    doc = _make_doc()
    before = _doc(db, doc).get().to_dict()
    out = svc.rename_document(UID, doc, "  ชื่อใหม่ ม.2  ")
    assert out == {"docId": doc, "fileName": "ชื่อใหม่ ม.2"}
    after = _doc(db, doc).get().to_dict()
    assert after["fileName"] == "ชื่อใหม่ ม.2"
    assert after["updatedAt"] == before["updatedAt"]


@pytest.mark.parametrize("name,code", [("", "name_empty"), ("   ", "name_empty"), (None, "name_empty"),
                                       (5, "name_empty"), ("ก" * 201, "name_too_long")])
def test_rename_bad_names(db, name, code):
    doc = _make_doc()
    with pytest.raises(svc.DocError) as e:
        svc.rename_document(UID, doc, name)
    assert e.value.code == code and e.value.status == 400
    assert _doc(db, doc).get().to_dict()["fileName"] == "เล่ม.pdf"


def test_rename_missing_or_other_users_doc(db):
    other = _make_doc(uid=OTHER)
    for doc in ("ไม่มี", other):
        with pytest.raises(svc.DocError) as e:
            svc.rename_document(UID, doc, "x")
        assert e.value.code == "not_found"
    assert not _doc(db, "ไม่มี").get().exists      # ไม่สร้างแฟ้มเปล่า


def test_api_rename(db, client):
    doc = _make_doc()
    r = client.patch(f"/documents/{doc}", json={"fileName": "ใหม่"})
    assert r.status_code == 200 and r.json() == {"docId": doc, "fileName": "ใหม่"}
    r = client.patch(f"/documents/{doc}", json={"name": "x"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
    r = client.patch("/documents/ไม่มี", json={"fileName": "x"})
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


# ---------------------------------------------------------------- ลบ (D5)

def _fill_everything(db, doc):
    """ใส่ของให้ครบทุกกล่องใต้เอกสาร (สรุป ข้อสอบ โน้ต ถาม-ตอบ)"""
    ref = _doc(db, doc)
    ref.collection("slots").document("summary").set({"overview": "x"})
    ref.collection("slots").document("quiz").set({"questions": [{"qid": "a1"}], "submits": []})
    doc_note.save_note(UID, doc, "โน้ตของเล่มนี้")
    ref.collection("qa").document("q1").set({"question": "?", "createdAt": 1})


def test_delete_removes_whole_branch_including_note_bug3(db):
    doc = _make_doc()
    keep = _make_doc(name="อีกเล่ม.pdf")
    _fill_everything(db, doc)
    prefix = ("users", UID, "documents", doc)
    kinds = {p[4] for p in db.paths(prefix) if len(p) > 4}
    assert kinds == {"parts", "chunks", "slots", "qa"}

    assert svc.delete_document(UID, doc) == {"ok": True, "docId": doc}
    assert db.paths(prefix) == []
    assert _doc(db, keep).get().exists
    assert db.paths(("users", UID, "documents", keep))       # เล่มอื่นไม่โดน


def test_delete_keeps_bank_questions_from_that_document(db):
    doc = _make_doc()
    q = (db.collection("users").document(UID).collection("bankSets").document("s1")
         .collection("questions").document("q1"))
    q.set({"question": "โจทย์", "source": {"docId": doc, "fileName": "เล่ม.pdf"}})
    svc.delete_document(UID, doc)
    assert q.get().exists and q.get().to_dict()["source"]["fileName"] == "เล่ม.pdf"


def test_delete_missing_is_404_and_other_user_untouched(db):
    other = _make_doc(uid=OTHER)
    with pytest.raises(svc.DocError) as e:
        svc.delete_document(UID, other)
    assert e.value.code == "not_found" and e.value.status == 404
    assert _doc(db, other, OTHER).get().exists


def test_delete_failure_is_error(db):
    doc = _make_doc()
    db.fail_next_commits = 1
    with pytest.raises(svc.DocError) as e:
        svc.delete_document(UID, doc)
    assert e.value.code == "delete_failed" and e.value.status == 500
    assert _doc(db, doc).get().exists


def test_api_delete(db, client):
    doc = _make_doc()
    r = client.delete(f"/documents/{doc}")
    assert r.status_code == 200 and r.json() == {"ok": True, "docId": doc}
    assert client.get(f"/documents/{doc}").status_code == 404
    assert client.get(f"/documents/{doc}/note").status_code == 404
    r = client.delete(f"/documents/{doc}")
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


# ---------------------------------------------------------------- โน้ต (N1)

def test_note_empty_before_first_save(db):
    doc = _make_doc()
    assert doc_note.get_note(UID, doc) == {"content": "", "updatedAt": None}


def test_note_save_and_read_back(db):
    doc = _make_doc()
    before = _doc(db, doc).get().to_dict()
    text = "  ทบทวนบทที่ 3\nก่อนสอบ  \n"
    out = doc_note.save_note(UID, doc, text)
    assert out["content"] == text                       # เก็บตามที่พิมพ์ ไม่ตัดช่องว่าง
    assert out["updatedAt"] is not None
    assert doc_note.get_note(UID, doc) == out
    cover = _doc(db, doc).get().to_dict()
    assert cover["hasNote"] is True and cover["status"] == "active"
    assert cover["updatedAt"] == before["updatedAt"]    # โน้ตไม่ขยับลำดับในรายการ
    assert svc.get_document(UID, doc)["hasNote"] is True


def test_note_cleared_sets_has_note_false_and_keeps_active(db):
    doc = _make_doc()
    doc_note.save_note(UID, doc, "x")
    doc_note.save_note(UID, doc, "   ")
    cover = _doc(db, doc).get().to_dict()
    assert cover["hasNote"] is False and cover["status"] == "active"


def test_note_limits_and_errors(db):
    doc = _make_doc()
    doc_note.save_note(UID, doc, "ก" * doc_note.NOTE_MAX_CHARS)     # พอดีเพดาน ผ่าน
    with pytest.raises(doc_note.NoteError) as e:
        doc_note.save_note(UID, doc, "ก" * (doc_note.NOTE_MAX_CHARS + 1))
    assert e.value.code == "note_too_long" and e.value.status == 413
    with pytest.raises(doc_note.NoteError) as e:
        doc_note.save_note(UID, doc, None)
    assert e.value.code == "bad_request"
    for fn in (lambda: doc_note.get_note(UID, "ไม่มี"), lambda: doc_note.save_note(UID, "ไม่มี", "x")):
        with pytest.raises(doc_note.NoteError) as e:
            fn()
        assert e.value.code == "not_found" and e.value.status == 404
    assert not db.paths(("users", UID, "documents", "ไม่มี"))       # ไม่สร้างโน้ตลอย


def test_note_of_other_user_is_not_found(db):
    other = _make_doc(uid=OTHER)
    with pytest.raises(doc_note.NoteError) as e:
        doc_note.get_note(UID, other)
    assert e.value.code == "not_found"


def test_api_note_round_trip(db, client):
    doc = _make_doc()
    r = client.get(f"/documents/{doc}/note")
    assert r.status_code == 200 and r.json() == {"content": "", "updatedAt": None}
    r = client.put(f"/documents/{doc}/note", json={"content": "จดไว้"})
    assert r.status_code == 200 and r.json()["content"] == "จดไว้" and r.json()["updatedAt"]
    assert client.get(f"/documents/{doc}/note").json()["content"] == "จดไว้"
    r = client.put(f"/documents/{doc}/note", json={})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
    assert client.get(f"/documents/{doc}").json()["hasNote"] is True
