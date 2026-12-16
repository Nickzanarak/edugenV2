"""GET /progress — หน้าความก้าวหน้า (05-plan07 ข้อ 6.2)"""
import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app.db import documents as dd
from app.main import app
from app.progress import progress_service as ps
from app.shared.config import settings
from app.shared.security import get_current_user
from tests.fake_firestore import FakeFirestore

UID = "u-progress"


def _t(day):
    return dt.datetime(2026, 12, day, tzinfo=dt.timezone.utc)


def _full(score, total, no=1):
    return {"no": no, "score": score, "total": total}


def _cover(name, *, submits=0, score=None, total=None, pending=0, day=1,
           last_full=None, prev_full=None, source="pdf"):
    return {
        "fileName": name, "sourceType": source, "updatedAt": _t(day), "reviewPending": pending,
        "quizStats": {"questionCount": 8, "submitCount": submits, "lastScore": score, "lastTotal": total,
                      "lastFull": last_full, "prevFull": prev_full},
    }


def _trend(last, prev):
    out = ps.summarize([("a", _cover("A", submits=2, score=1, total=1, last_full=last, prev_full=prev))])
    return out["books"][0]["trend"]


# ---------------------------------------------------------------- summarize (ฟังก์ชันล้วน)

def test_summarize_totals_and_lists():
    out = ps.summarize([
        ("a", _cover("A", submits=2, score=6, total=8, pending=1, day=3)),
        ("b", _cover("B", submits=1, score=3, total=4, pending=2, day=5, source="text")),
        ("c", _cover("C", day=9)),                      # ไม่เคยส่ง
    ])
    assert out["totals"] == {"books": 2, "score": 9, "total": 12, "pending": 3}
    assert [b["docId"] for b in out["books"]] == ["b", "a"]          # ใช้ล่าสุดก่อน
    assert "c" not in [b["docId"] for b in out["books"] + out["needReview"]]
    b = out["books"][0]
    assert b == {"docId": "b", "fileName": "B", "sourceType": "text", "lastScore": 3, "lastTotal": 4,
                 "submitCount": 1, "trend": None, "updatedAt": _t(5)}


def test_need_review_sorting():
    out = ps.summarize([
        ("a", _cover("A", submits=1, score=1, total=4, pending=1, day=9)),
        ("b", _cover("B", submits=1, score=2, total=4, pending=3, day=1)),
        ("c", _cover("C", submits=1, score=0, total=4, pending=3, day=5)),
        ("d", _cover("D", submits=1, score=4, total=4, pending=0, day=7)),   # ไม่มีช่วงค้าง
    ])
    assert [r["docId"] for r in out["needReview"]] == ["c", "b", "a"]       # ค้างมากก่อน · เท่ากัน = ใหม่ก่อน
    assert out["needReview"][0] == {"docId": "c", "fileName": "C", "lastScore": 0, "lastTotal": 4,
                                    "pending": 3, "updatedAt": _t(5)}


def test_trend():
    assert _trend(_full(9, 10, 2), _full(8, 10)) == "up"
    assert _trend(_full(8, 10, 2), _full(9, 10)) == "down"
    assert _trend(_full(8, 10, 2), _full(8, 10)) is None
    assert _trend(_full(4, 5, 2), _full(8, 10)) is None        # 80% เท่ากัน แม้จำนวนข้อต่างกัน
    assert _trend(_full(9, 10), None) is None                  # รอบทำทั้งชุดยังไม่ถึง 2 ครั้ง
    assert _trend(None, None) is None
    assert _trend(_full(0, 0, 2), _full(8, 10)) is None        # ไม่มีข้อ = เทียบไม่ได้


def test_old_cover_without_new_fields():
    """Review Focus 1: ปกเก่าไม่มี reviewPending / lastFull / prevFull · ปกที่ไม่มี quizStats เลย"""
    old = {"fileName": "เก่า", "sourceType": "pdf", "updatedAt": _t(2),
           "quizStats": {"questionCount": 4, "submitCount": 3, "lastScore": 2, "lastTotal": 4}}
    bare = {"fileName": "ไม่มีสถิติ", "sourceType": "pdf", "updatedAt": _t(3)}
    out = ps.summarize([("old", old), ("bare", bare)])
    assert out["totals"] == {"books": 1, "score": 2, "total": 4, "pending": 0}
    assert out["needReview"] == []
    assert [(b["docId"], b["trend"]) for b in out["books"]] == [("old", None)]


def test_summarize_empty():
    assert ps.summarize([]) == {"totals": {"books": 0, "score": 0, "total": 0, "pending": 0},
                                "needReview": [], "books": []}


# ---------------------------------------------------------------- API

@pytest.fixture
def db(monkeypatch):
    fake = FakeFirestore()
    monkeypatch.setattr(dd, "_get_db", lambda: fake)
    return fake


def _put(db, doc_id, cover):
    db.collection("users").document(UID).collection("documents").document(doc_id).set(cover)


def test_progress_api(db):
    _put(db, "a", _cover("A", submits=2, score=6, total=8, pending=1, day=3,
                         last_full=_full(6, 8, 2), prev_full=_full(4, 8)))
    _put(db, "b", _cover("B", day=4))
    app.dependency_overrides[get_current_user] = lambda: UID
    try:
        res = TestClient(app).get("/progress")
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert res.status_code == 200
    body = res.json()
    assert body["totals"] == {"books": 1, "score": 6, "total": 8, "pending": 1}
    assert [r["docId"] for r in body["needReview"]] == ["a"]
    assert body["books"][0]["trend"] == "up"
    assert body["books"][0]["updatedAt"].startswith("2026-12-03")
    assert set(body["books"][0]) == {"docId", "fileName", "sourceType", "lastScore", "lastTotal",
                                     "submitCount", "trend", "updatedAt"}


def test_progress_requires_login(monkeypatch, db):
    monkeypatch.setattr(settings, "ALLOW_DEMO_AUTH", False)
    client = TestClient(app)
    other = client.get("/documents")                      # ทางอื่นที่ต้องล็อกอิน
    res = client.get("/progress")
    assert other.status_code == 401
    assert res.status_code == other.status_code
    assert res.json() == other.json()
