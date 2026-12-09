"""เทสต์ตัวอ่าน PDF (reading/pdf_reader.py) และประตูเก่า /pdf/extract

สร้าง PDF ขึ้นในเทสต์เอง · vision ไม่ยิงจริง (แทนที่ _call_vision)
"""
import asyncio

import fitz
import pytest
from fastapi.testclient import TestClient

import app.reading.pdf_reader as pr
from app.main import app
from app.shared.security import get_current_user


def _make_pdf(pages, image_on=()):
    """pages = ข้อความของแต่ละหน้า ("" = หน้าว่าง) · image_on = ตำแหน่งหน้า (เริ่ม 0) ที่ใส่รูปใหญ่"""
    doc = fitz.open()
    for i, text in enumerate(pages):
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
        if i in image_on:
            pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 60, 60), False)
            pix.clear_with(180)
            page.insert_image(fitz.Rect(72, 120, 472, 520), pixmap=pix)  # กินพื้นที่เกิน 15% ของหน้า
    raw = doc.tobytes()
    doc.close()
    return raw


def _read(raw, **kw):
    return asyncio.run(pr.read_pdf_pages(raw, **kw))


class _Vision:
    """แทน _call_vision: replies = สิ่งที่จะตอบทีละครั้ง (Exception = พัง)"""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    def __call__(self, png_b64):
        self.calls += 1
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


# ---------- ข้อความปกติ ----------

def test_text_pages_labeled_and_empty_page_skipped():
    raw = _make_pdf(["Cell basics", "", "Heart has four rooms"])
    res = _read(raw)
    assert res.page_count == 3
    assert res.vision_pages == [] and res.vision_failed_pages == []
    text = pr.join_labeled_pages(res.page_texts)
    assert text == "[หน้า 1]\nCell basics\n\n[หน้า 3]\nHeart has four rooms"


def test_unopenable_file_gives_code():
    with pytest.raises(pr.PdfReadError) as e:
        _read(b"this is not a pdf")
    assert e.value.code == "pdf_unreadable"


def test_too_many_pages_stops_before_vision(monkeypatch):
    fake = _Vision("never")
    monkeypatch.setattr(pr, "_call_vision", fake)
    raw = _make_pdf(["a", "b", "c"], image_on={0})
    with pytest.raises(pr.PdfReadError) as e:
        _read(raw, max_pages=2)
    assert e.value.code == "too_many_pages"
    assert fake.calls == 0


def test_max_pages_equal_is_allowed():
    res = _read(_make_pdf(["a", "b"]), max_pages=2)
    assert res.page_count == 2


# ---------- vision ----------

def test_vision_replaces_image_page(monkeypatch):
    fake = _Vision("diagram of a cell")
    monkeypatch.setattr(pr, "_call_vision", fake)
    res = _read(_make_pdf(["intro", "Figure 1"], image_on={1}))
    assert res.vision_pages == [2]
    assert res.page_texts[1] == "diagram of a cell"
    assert res.vision_failed_pages == []
    assert fake.calls == 1


def test_vision_retries_once_then_succeeds(monkeypatch):
    fake = _Vision(RuntimeError("timeout"), "second try ok")
    monkeypatch.setattr(pr, "_call_vision", fake)
    res = _read(_make_pdf(["Figure 1"], image_on={0}))
    assert res.page_texts[0] == "second try ok"
    assert res.vision_failed_pages == []
    assert fake.calls == 2


def test_vision_empty_answer_counts_as_failure_and_retries(monkeypatch):
    fake = _Vision("", "ok now")
    monkeypatch.setattr(pr, "_call_vision", fake)
    res = _read(_make_pdf(["Figure 1"], image_on={0}))
    assert res.page_texts[0] == "ok now"
    assert fake.calls == 2


def test_vision_fails_twice_keeps_text_and_records_page(monkeypatch):
    fake = _Vision(RuntimeError("x"), RuntimeError("y"))
    monkeypatch.setattr(pr, "_call_vision", fake)
    res = _read(_make_pdf(["intro", "Figure 1"], image_on={1}))
    assert res.page_texts[1] == "Figure 1\n"  # ข้อความปกติของหน้านั้นยังอยู่
    assert res.vision_failed_pages == [2]
    assert fake.calls == 2  # ลองใหม่แค่ 1 ครั้ง


def test_image_only_page_failed_is_recorded(monkeypatch):
    """หน้าที่มีแต่รูป vision พัง = หน้านั้นไม่มีข้อความ แต่ต้องจดเลขหน้าไว้ (เดิมหายเงียบ)"""
    monkeypatch.setattr(pr, "_call_vision", _Vision(RuntimeError("x"), RuntimeError("y")))
    res = _read(_make_pdf(["intro", ""], image_on={1}))
    assert pr.join_labeled_pages(res.page_texts) == "[หน้า 1]\nintro"
    assert res.vision_failed_pages == [2]


def test_vision_prompt_newline_fixed():
    p = pr.VISION_PROMPT
    assert "ห้ามบรรยายการออกแบบของภาพ\n4. ห้ามบรรยายลักษณะการออกแบบของภาพ" in p
    assert p.count("\n") == 8


# ---------- ประตูเก่า /pdf/extract (หน้าเว็บปัจจุบันยังใช้) ----------

@pytest.fixture
def client():
    app.dependency_overrides[get_current_user] = lambda: "test-user"
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


def test_old_extract_route_same_output(client):
    raw = _make_pdf(["Cell basics", "", "Heart"])
    r = client.post("/pdf/extract", files={"pdf": ("a.pdf", raw, "application/pdf")})
    assert r.status_code == 200
    assert r.json() == {"text": "[หน้า 1]\nCell basics\n\n[หน้า 3]\nHeart"}


def test_old_extract_route_rejects_non_pdf(client):
    r = client.post("/pdf/extract", files={"pdf": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 400


def test_old_extract_route_unopenable_422(client):
    r = client.post("/pdf/extract", files={"pdf": ("a.pdf", b"junk", "application/pdf")})
    assert r.status_code == 422
    assert r.json()["detail"] == "ไม่สามารถเปิดไฟล์ PDF ได้"


def test_old_extract_route_empty_pdf_422(client):
    r = client.post("/pdf/extract", files={"pdf": ("a.pdf", _make_pdf(["", ""]), "application/pdf")})
    assert r.status_code == 422
    assert r.json()["detail"] == "ไม่สามารถอ่านข้อความได้ (อาจเป็นไฟล์สแกน)"
