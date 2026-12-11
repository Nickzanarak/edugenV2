"""สคริปต์ล้างข้อมูล tools/firestore_cleanup.py (รอบ ฉ) กับ Firestore ปลอม

- ค่าเริ่มต้นนับอย่างเดียว ไม่ลบ · ลบจริงต้อง --delete --confirm ลบ
- old-data ลบแค่ของระบบเดิมตามรายการ · เอกสาร 4 ชิ้นที่เก็บไว้ไม่หาย · ของระบบใหม่ของบัญชีจริงไม่แตะ
- test-users ลบเฉพาะ users/test-* · กันเอกสารที่เก็บไว้เสมอ เว้นแต่ --include-kept
"""
import pytest

from tools import firestore_cleanup as fc
from tests.fake_firestore import FakeFirestore

KEEP = sorted(fc.KEEP_DOCS["test-redesign-b"])
REAL = "GoogleUid123456"


def _seed():
    db = FakeFirestore()
    u = lambda uid: db.collection("users").document(uid)
    real = u(REAL)
    real.set({"email": "x", "lastSeenAt": 1})
    for i in range(3):
        real.collection("histories").document(f"h{i}").set({"content": "เก่า"})
        real.collection("notes").document(f"n{i}").set({"content": "โน้ตเก่า"})
    real.collection("bank").document("questions").set({"items": []})
    real.collection("bank").document("quizzes").set({"items": []})
    real.collection("summaries").document("s1").set({"status": "ok"})
    real.collection("documents").document("newdoc").set({"fileName": "ระบบใหม่"})
    real.collection("bankSets").document("set1").set({"title": "ชุดใหม่"})
    u("test-user").collection("summaries").document("s1").set({})
    u("test-user").collection("summaries").document("s2").set({})
    b = u("test-redesign-b")
    for d in KEEP + ["fake1", "fake2"]:
        doc = b.collection("documents").document(d)
        doc.set({"fileName": d})
        doc.collection("chunks").document("001").set({"text": "x"})
        doc.collection("slots").document("quiz").set({"questions": []})
    b.collection("summaries").document("s1").set({"source": "document"})
    return db


def _count(db, *prefix):
    return len(db.paths(("users",) + prefix))


def test_old_data_count_only_writes_nothing():
    db = _seed()
    before = dict(db.docs)
    items, kept = fc.plan_old_data(db)
    assert db.docs == before
    labels = {i.label: i.count for i in items}
    assert labels == {
        "users/Google…/histories": 3, "users/Google…/notes": 3, "users/Google…/bank": 2,
        "users/Google…/summaries": 1, "users/Google… (แฟ้มข้อมูลบัญชี)": 1,
        "users/test-user/summaries": 2,
        "users/test-redesign-b/documents/fake1": 3, "users/test-redesign-b/documents/fake2": 3,
    }
    text = "\n".join(kept)
    for d in KEEP:
        assert f"documents/{d} 3 แฟ้ม" in text
    assert "users/Google…/documents/newdoc" in text and "bankSets 1 แฟ้ม" in text
    assert "test-redesign-b/summaries 1 แฟ้ม" in text


def test_old_data_delete_then_recount_is_empty():
    db = _seed()
    assert fc.run(db, fc.plan_old_data, delete=True) == 0
    assert fc.plan_old_data(db)[0] == []
    for d in KEEP:
        assert _count(db, "test-redesign-b", "documents", d) == 3
    assert _count(db, "test-redesign-b", "documents", "fake1") == 0
    assert _count(db, REAL, "histories") == _count(db, REAL, "notes") == _count(db, REAL, "bank") == 0
    assert not db.collection("users").document(REAL).get().exists
    assert _count(db, REAL, "documents") == 1 and _count(db, REAL, "bankSets") == 1   # ของระบบใหม่ไม่แตะ
    assert _count(db, "test-redesign-b", "summaries") == 1
    assert _count(db, "test-user") == 0


def test_test_users_keeps_kept_docs_by_default():
    db = _seed()
    items, kept = fc.plan_test_users(db)
    labels = {i.label for i in items}
    assert labels == {"users/test-user/summaries", "users/test-redesign-b/documents/fake1",
                      "users/test-redesign-b/documents/fake2", "users/test-redesign-b/summaries"}
    fc.run(db, fc.plan_test_users, delete=True)
    for d in KEEP:
        assert _count(db, "test-redesign-b", "documents", d) == 3
    assert _count(db, REAL) == 12                     # บัญชีจริงไม่โดนเลย


def test_test_users_include_kept_and_uid_filter():
    db = _seed()
    items, _ = fc.plan_test_users(db, uid="test-user")
    assert {i.label for i in items} == {"users/test-user/summaries"}
    items, kept = fc.plan_test_users(db, uid="test-redesign-b", include_kept=True)
    assert {i.label for i in items} == {"users/test-redesign-b/documents", "users/test-redesign-b/summaries"}
    assert kept == []
    with pytest.raises(ValueError):
        fc.plan_test_users(db, uid=REAL)


def test_delete_needs_confirm_word(capsys):
    assert fc.main(["old-data", "--delete"]) == 2
    assert fc.main(["old-data", "--delete", "--confirm", "yes"]) == 2
    assert "--confirm ลบ" in capsys.readouterr().out
