"""เทสต์ชั้น DB แบบใหม่ (db/documents.py) ด้วย Firestore ปลอม (tests/fake_firestore.py)"""
import zlib

import pytest

import app.db.documents as dd
import app.chunking.topic_chunker as tc
from tests.fake_firestore import FakeFirestore, FakeLimitError

UID = "test-user"


def _pdf_text(n_pages, chars_per_page=1200):
    return "\n\n".join(f"[หน้า {i}]\n" + (f"p{i} " + "ก" * chars_per_page)[:chars_per_page]
                       for i in range(1, n_pages + 1))


def _plan(text, raw="1-6, 7-14, 15-20", source_type="pdf"):
    return tc.plan_chunks(text, source_type, ask_ai=lambda p: raw)


def _records(text, plan, **kw):
    return dd.build_records(file_name="สุขศึกษา.pdf", source_type="pdf", text=text, plan=plan, **kw)


@pytest.fixture
def db(monkeypatch):
    fake = FakeFirestore()
    monkeypatch.setattr(dd, "_get_db", lambda: fake)
    return fake


# ---------- ท่อนเนื้อหาเต็ม ----------

def test_split_parts_thai_never_cuts_a_character():
    text = "ก" * 500_000          # 1.5 ล้านไบต์
    parts = dd.split_parts(text)
    assert len(parts) == 3
    assert all(len(p.encode("utf-8")) <= dd.PART_MAX_BYTES for p in parts)
    assert "".join(parts) == text


def test_split_parts_mixed_and_small():
    text = "abcกขค" * 10
    assert dd.split_parts(text, max_bytes=7) and "".join(dd.split_parts(text, max_bytes=7)) == text
    assert dd.split_parts("") == [""]


# ---------- กล่องก้อน: บีบอัด ----------

def test_pack_small_text_stays_plain():
    box = dd.pack_chunk_text("สวัสดี")
    assert box == {"text": "สวัสดี", "textZip": None, "compressed": False}


def test_pack_big_text_is_compressed_and_round_trips():
    text = "หัวใจมี 4 ห้อง " * 60_000      # ราว 1.4 MB
    box = dd.pack_chunk_text(text)
    assert box["compressed"] is True and box["text"] is None
    assert len(box["textZip"]) < dd.BOX_TEXT_MAX_BYTES
    box["chunkHash"] = dd.text_hash(text)
    assert dd.unpack_chunk_text(box) == text


def test_unpack_detects_wrong_hash():
    box = {"no": 3, "compressed": True, "textZip": zlib.compress("ผิด".encode()), "chunkHash": dd.text_hash("ถูก")}
    with pytest.raises(dd.DocumentCorrupt, match="md5"):
        dd.unpack_chunk_text(box)


def test_unpack_detects_broken_zip():
    with pytest.raises(dd.DocumentCorrupt, match="คลาย"):
        dd.unpack_chunk_text({"no": 1, "compressed": True, "textZip": b"not zlib"})


# ---------- เขียนครบในครั้งเดียว ----------

def test_create_writes_cover_parts_chunks_in_one_batch(db):
    text = _pdf_text(20)
    plan = _plan(text)
    doc_id = dd.create_document(UID, _records(text, plan, vision_failed_pages=[5]))

    assert db.commits == [1 + 3 + 1]       # ท่อน 1 + กล่อง 3 + ปก 1 ใน batch เดียว
    base = ("users", UID, "documents", doc_id)
    assert db.paths(base) == [base, base + ("chunks", "001"), base + ("chunks", "002"),
                              base + ("chunks", "003"), base + ("parts", "0000")]

    cover = dd.get_cover(UID, doc_id)
    assert cover["status"] == "draft" and cover["summaryState"] == "none"
    assert cover["topicCount"] == 3 and cover["pageCount"] == 20
    assert cover["charCount"] == len(text) and cover["partCount"] == 1
    assert cover["visionFailedPages"] == [5]
    ch = cover["chunking"]
    assert ch["method"] == "topic" and ch["aiRaw"] == "1-6, 7-14, 15-20"
    assert ch["groups"] == [{"start": 1, "end": 6}, {"start": 7, "end": 14}, {"start": 15, "end": 20}]
    assert ch["chunkCount"] == 3 and ch["textHash"] == cover["textHash"] == dd.text_hash(text)
    assert cover["schemaVersion"] == 1 and cover["migratedFrom"] is None

    box = db.docs[base + ("chunks", "002")]
    assert (box["no"], box["start"], box["end"]) == (2, 7, 14)
    assert box["groups"] == [{"start": 7, "end": 14}]
    assert box["compressed"] is False and box["text"].startswith("[หน้า 7]")
    assert box["summary"] is None and box["topics"] is None and box["chunkingVersion"] == 1


def test_read_back_full_text_and_chunks(db):
    text = _pdf_text(20)
    plan = _plan(text)
    doc_id = dd.create_document(UID, _records(text, plan))
    assert dd.read_full_text(UID, doc_id) == text
    chunks = dd.read_chunks(UID, doc_id)
    assert [c["text"] for c in chunks] == [c.text for c in plan.chunks]


def test_big_chunk_goes_through_compression_path(db):
    """บังคับทางบีบอัด: ก้อนเดียวใหญ่ราว 1.5 MB (เกิน 1 MiB ต่อแฟ้มถ้าไม่บีบ · ยังไม่ถึงตัวกันพัง)"""
    text = _pdf_text(280, 1800)              # 280 หน้า × 1,800 ตัวอักษรไทย ≈ 236,000 โทเคน
    plan = _plan(text, raw="1-280")
    assert len(plan.chunks) == 1 and len(plan.chunks[0].text.encode()) > 1_400_000
    doc_id = dd.create_document(UID, _records(text, plan))

    box = db.docs[("users", UID, "documents", doc_id, "chunks", "001")]
    assert box["compressed"] is True and box["text"] is None and isinstance(box["textZip"], bytes)
    assert dd.read_chunks(UID, doc_id)[0]["text"] == plan.chunks[0].text
    assert dd.get_cover(UID, doc_id)["partCount"] == len(dd.split_parts(text)) == 3
    assert dd.read_full_text(UID, doc_id) == text


def test_without_compression_firestore_would_refuse(db, monkeypatch):
    """ยืนยันว่าเทสต์ข้างบนวิ่งทางบีบอัดจริง: ปิดการบีบแล้ว Firestore ปลอมต้องปฏิเสธ"""
    text = _pdf_text(280, 1800)
    plan = _plan(text, raw="1-280")
    monkeypatch.setattr(dd, "BOX_TEXT_MAX_BYTES", 10**9)
    real_pack = dd.pack_chunk_text
    monkeypatch.setattr(dd, "pack_chunk_text", lambda t, max_bytes=10**9: real_pack(t, max_bytes))
    with pytest.raises(FakeLimitError):
        dd.create_document(UID, _records(text, plan))
    assert db.docs == {}


def test_huge_document_splits_batches_cover_last(db, monkeypatch):
    monkeypatch.setattr(dd, "BATCH_BUDGET_BYTES", 50_000)
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    assert len(db.commits) > 1
    assert dd.get_cover(UID, doc_id)["chunking"]["chunkCount"] == 3
    assert dd.read_full_text(UID, doc_id) == text


def test_failed_commit_leaves_nothing(db):
    db.fail_next_commits = 1
    text = _pdf_text(20)
    with pytest.raises(RuntimeError):
        dd.create_document(UID, _records(text, _plan(text)))
    assert db.docs == {}


def test_failed_second_batch_cleans_up_first(db, monkeypatch):
    monkeypatch.setattr(dd, "BATCH_BUDGET_BYTES", 50_000)
    text = _pdf_text(20)
    records = _records(text, _plan(text))
    real_batch = db.batch
    calls = {"n": 0}

    def flaky_batch():
        calls["n"] += 1
        if calls["n"] == 2:
            db.fail_next_commits = 1
        return real_batch()

    db.batch = flaky_batch
    with pytest.raises(RuntimeError):
        dd.create_document(UID, records)
    assert db.docs == {}


# ---------- อ่านแล้วเจอของเสีย ----------

def test_missing_part_is_reported(db):
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    del db.docs[("users", UID, "documents", doc_id, "parts", "0000")]
    with pytest.raises(dd.DocumentCorrupt, match="ท่อน"):
        dd.read_full_text(UID, doc_id)


def test_changed_part_fails_md5(db):
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    db.docs[("users", UID, "documents", doc_id, "parts", "0000")]["text"] = "แก้แล้ว"
    with pytest.raises(dd.DocumentCorrupt, match="md5"):
        dd.read_full_text(UID, doc_id)


def test_missing_chunk_box_is_reported(db):
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    del db.docs[("users", UID, "documents", doc_id, "chunks", "002")]
    with pytest.raises(dd.DocumentCorrupt, match="002"):
        dd.read_chunks(UID, doc_id)


def test_chunk_box_from_other_document_is_rejected(db):
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    db.docs[("users", UID, "documents", doc_id, "chunks", "001")]["textHash"] = "other"
    with pytest.raises(dd.DocumentCorrupt, match="ไม่ใช่ของเอกสารนี้"):
        dd.read_chunks(UID, doc_id)


def test_read_chunk_returns_one_box_with_text(db):
    """อ่านกล่องก้อนกล่องเดียว (ข้อทบทวน 05-plan07 ข้อ 5.3) · เช็ก textHash + คลายบีบอัดแบบ read_chunks"""
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    box = dd.read_chunk(UID, doc_id, 2)
    assert box["no"] == 2 and (box["start"], box["end"]) == (7, 14)
    assert box["text"] == dd.read_chunks(UID, doc_id)[1]["text"]
    assert "textZip" not in box


def test_read_chunk_missing_raises_corrupt(db):
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    with pytest.raises(dd.DocumentCorrupt, match="004"):
        dd.read_chunk(UID, doc_id, 4)
    db.docs[("users", UID, "documents", doc_id, "chunks", "001")]["textHash"] = "other"
    with pytest.raises(dd.DocumentCorrupt, match="ไม่ใช่ของเอกสารนี้"):
        dd.read_chunk(UID, doc_id, 1)


def test_get_cover_missing_returns_none(db):
    assert dd.get_cover(UID, "nope") is None


def test_no_firestore_raises(monkeypatch):
    monkeypatch.setattr(dd.firebase, "get_firestore_db", lambda: None)
    with pytest.raises(dd.DbUnavailable):
        dd._get_db()


def test_other_users_documents_are_separate(db):
    text = _pdf_text(20)
    doc_id = dd.create_document(UID, _records(text, _plan(text)))
    assert dd.get_cover("test-other", doc_id) is None
