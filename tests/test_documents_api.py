"""เทสต์ประตูเอกสารแบบใหม่ POST/GET /documents · Firestore ปลอม · AI ปลอม · ไม่เสียเงิน"""
import fitz
import pytest
from fastapi.testclient import TestClient

import app.chunking.topic_chunker as tc
import app.db.documents as dd
import app.documents.document_service as svc
import app.reading.pdf_reader as pr
from app.main import app
from app.shared.security import get_current_user
from tests.fake_firestore import FakeFirestore

UID = "test-user"


def _make_pdf(pages, image_on=()):
    doc = fitz.open()
    for i, text in enumerate(pages):
        page = doc.new_page()
        if text:
            page.insert_textbox(fitz.Rect(36, 36, 559, 806), text, fontsize=6)
        if i in image_on:
            pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 60), False)
            pix.clear_with(180)
            page.insert_image(fitz.Rect(72, 120, 472, 520), pixmap=pix)
    raw = doc.tobytes()
    doc.close()
    return raw


class _AI:
    def __init__(self, reply="1-2, 3-4"):
        self.reply = reply
        self.calls = 0

    def __call__(self, prompt):
        self.calls += 1
        return self.reply


@pytest.fixture
def env(monkeypatch):
    db = FakeFirestore()
    ai = _AI()
    monkeypatch.setattr(dd, "_get_db", lambda: db)
    monkeypatch.setattr(tc, "_ask_ai_default", ai)
    app.dependency_overrides[get_current_user] = lambda: UID
    yield TestClient(app), db, ai
    app.dependency_overrides.pop(get_current_user, None)


def _post_pdf(client, raw, name="ชีท.pdf"):
    return client.post("/documents", files={"pdf": (name, raw, "application/pdf")})


# ---------- PDF ----------

def test_upload_pdf_creates_document(env):
    client, db, ai = env
    r = _post_pdf(client, _make_pdf(["page one " * 200, "page two " * 200, "three " * 200, "four " * 200]))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sourceType"] == "pdf" and body["fileName"] == "ชีท.pdf"
    assert body["pageCount"] == 4 and body["topicCount"] == 2 and body["chunkCount"] == 2
    assert body["method"] == "topic" and body["visionFailedPages"] == []
    assert ai.calls == 1

    cover = dd.get_cover(UID, body["docId"])
    assert cover["summaryState"] == "none" and cover["status"] == "draft"
    chunks = dd.read_chunks(UID, body["docId"])
    assert chunks[0]["text"].startswith("[หน้า 1]\npage one")
    assert dd.read_full_text(UID, body["docId"]).startswith("[หน้า 1]")


def test_upload_pdf_records_failed_vision_pages(env, monkeypatch):
    client, db, ai = env
    monkeypatch.setattr(pr, "_call_vision", lambda b64: (_ for _ in ()).throw(RuntimeError("x")))
    r = _post_pdf(client, _make_pdf(["intro text", "Figure"], image_on={1}))
    assert r.status_code == 200, r.text
    assert r.json()["visionFailedPages"] == [2]
    assert dd.get_cover(UID, r.json()["docId"])["visionFailedPages"] == [2]


def test_short_pdf_uses_fallback_without_ai(env):
    client, db, ai = env
    r = _post_pdf(client, _make_pdf(["only one page"]))
    assert r.json()["method"] == "fallback" and r.json()["chunkCount"] == 1
    assert ai.calls == 0


@pytest.mark.parametrize("name,raw,status,code", [
    ("a.txt", b"hello", 400, "not_pdf"),
    ("a.pdf", b"junk", 422, "pdf_unreadable"),
])
def test_bad_files(env, name, raw, status, code):
    client, db, ai = env
    r = _post_pdf(client, raw, name)
    assert r.status_code == status
    assert r.json()["detail"]["code"] == code
    assert db.docs == {}


def test_scanned_pdf_without_text(env):
    client, db, _ = env
    r = _post_pdf(client, _make_pdf(["", ""]))
    assert r.status_code == 422 and r.json()["detail"]["code"] == "pdf_no_text"
    assert db.docs == {}


def test_too_many_pages(env, monkeypatch):
    client, db, ai = env
    monkeypatch.setattr(svc, "MAX_PDF_PAGES", 3)
    r = _post_pdf(client, _make_pdf(["a", "b", "c", "d"]))
    assert r.status_code == 413 and r.json()["detail"]["code"] == "too_many_pages"
    assert db.docs == {} and ai.calls == 0


def test_file_too_large(env, monkeypatch):
    client, db, _ = env
    monkeypatch.setattr(svc, "MAX_PDF_BYTES", 100)
    r = _post_pdf(client, _make_pdf(["a"]))
    assert r.status_code == 413 and r.json()["detail"]["code"] == "file_too_large"
    assert db.docs == {}


def test_real_caps():
    assert svc.MAX_PDF_BYTES == 50 * 1024 * 1024 and svc.MAX_PDF_PAGES == 500


# ---------- ข้อความพิมพ์เอง ----------

def test_typed_text_is_one_document_with_pseudo_pages(env):
    client, db, ai = env
    text = "\n\n".join(f"ย่อหน้า {i} " + "ง" * 700 for i in range(10))   # ราว 5 หน้าจำลอง
    r = client.post("/documents", json={"text": text})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["sourceType"] == "text" and body["fileName"] == "ข้อความที่พิมพ์"
    assert body["pageCount"] == 5 and body["method"] == "topic"
    full = dd.read_full_text(UID, body["docId"])
    assert full == text                                           # เก็บตามที่พิมพ์
    chunks = dd.read_chunks(UID, body["docId"])
    assert "[หน้า" not in "".join(c["text"] for c in chunks)       # ไม่มีป้ายหน้าจำลอง


def test_typed_text_custom_name_and_short(env):
    client, db, ai = env
    r = client.post("/documents", json={"text": "สั้น ๆ", "fileName": "  โน้ตเคมี  "})
    assert r.json()["fileName"] == "โน้ตเคมี" and r.json()["chunkCount"] == 1
    assert ai.calls == 0


def test_typed_text_empty_and_too_long(env, monkeypatch):
    client, db, _ = env
    r = client.post("/documents", json={"text": "   \n "})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "text_empty"
    monkeypatch.setattr(svc, "MAX_TEXT_CHARS", 10)
    r = client.post("/documents", json={"text": "ก" * 11})
    assert r.status_code == 413 and r.json()["detail"]["code"] == "text_too_long"
    assert db.docs == {}


def test_typed_text_over_1mb_goes_through_json(env):
    """ข้อความไทยราว 1.2 MB: ถ้าส่งเป็นฟอร์ม FastAPI ปฏิเสธที่ 1 MB · ส่ง JSON ผ่าน และกล่องก้อนถูกบีบอัด"""
    client, db, _ = env
    text = "\n\n".join(f"ย่อหน้า {i} " + "จ" * 990 for i in range(400))
    assert len(text.encode()) > 1_100_000
    r = client.post("/documents", json={"text": text})
    assert r.status_code == 200, r.text
    doc_id = r.json()["docId"]
    assert dd.read_full_text(UID, doc_id) == text
    chunks = dd.read_chunks(UID, doc_id)
    assert any(c["compressed"] for c in chunks)
    assert "".join(c["text"] for c in chunks).replace("\n", "") == text.replace("\n", "")


@pytest.mark.parametrize("kwargs", [
    {"data": {"text": "x"}},                                              # ฟอร์มแบบเก่า ไม่มีไฟล์
    {"files": {"other": ("a.pdf", b"x", "application/pdf")}},             # ฟอร์มแต่ไม่มีฟิลด์ pdf
    {"json": {"fileName": "x"}},                                          # JSON ไม่มี text
    {"json": ["x"]},                                                      # JSON ผิดรูป
    {"content": b"{bad json", "headers": {"content-type": "application/json"}},
    {"content": b"hello", "headers": {"content-type": "text/plain"}},
])
def test_bad_requests(env, kwargs):
    client, db, _ = env
    r = client.post("/documents", **kwargs)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_request"
    assert db.docs == {}


def test_openapi_documents_both_body_types():
    spec = app.openapi()["paths"]["/documents"]["post"]["requestBody"]["content"]
    assert set(spec) == {"multipart/form-data", "application/json"}


# ---------- DB พัง ----------

def test_save_failure_returns_code_and_leaves_nothing(env):
    client, db, _ = env
    db.fail_next_commits = 1
    r = client.post("/documents", json={"text": "ข้อความ"})
    assert r.status_code == 500 and r.json()["detail"]["code"] == "save_failed"
    assert db.docs == {}


def test_db_unavailable(env, monkeypatch):
    client, _, _ = env

    def unavailable():
        raise dd.DbUnavailable("x")

    monkeypatch.setattr(dd, "_get_db", unavailable)
    r = client.post("/documents", json={"text": "ข้อความ"})
    assert r.status_code == 503 and r.json()["detail"]["code"] == "db_unavailable"


# ---------- GET /documents/{docId} ----------

def test_get_document_cover(env):
    client, _, _ = env
    doc_id = client.post("/documents", json={"text": "ข้อความ"}).json()["docId"]
    r = client.get(f"/documents/{doc_id}")
    assert r.status_code == 200
    body = r.json()
    assert body["docId"] == doc_id and body["summaryState"] == "none" and body["topicCount"] == 1
    assert body["chunking"] == {"method": "fallback", "chunkCount": 1, "groups": [{"start": 1, "end": 1}]}
    assert "textHash" not in body and "aiRaw" not in body["chunking"]
    assert body["createdAt"]


def test_get_document_not_found_and_other_user(env):
    client, _, _ = env
    doc_id = client.post("/documents", json={"text": "ข้อความ"}).json()["docId"]
    assert client.get("/documents/nope").json()["detail"]["code"] == "not_found"
    app.dependency_overrides[get_current_user] = lambda: "test-other"
    r = client.get(f"/documents/{doc_id}")
    assert r.status_code == 404
