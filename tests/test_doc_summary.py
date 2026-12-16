"""เทสต์สรุปแบบใหม่ (app/summary/doc_summary.py + API /documents/{docId}/summary)
Firestore ปลอม · AI ปลอม · ไม่เสียเงิน

กติกา (ไฟล์ไอเดีย 02 + คำตอบเจ้าของรอบ ค):
- อ่านเนื้อหาจากกล่องก้อน · Map ทุกก้อนพร้อมกัน เก็บผลลงกล่อง · Reduce มีงบ
- ด่านหลัง Reduce: เรื่องที่ไม่มีหัวข้อช่วงหน้าทับ → เติมจากผล Map (ไม่เรียก AI)
- Map / Reduce พัง: ลองใหม่ 1 ครั้ง ยังพัง = งานพัง · กดใหม่ทำเฉพาะส่วนที่ยังไม่เสร็จ · ไม่เอาผลดิบมาต่อกัน
- สรุปได้ครั้งเดียวต่อเอกสาร
"""
import datetime
import json
import re

import pytest
from fastapi.testclient import TestClient

import app.chunking.topic_chunker as tc
import app.db.documents as dd
import app.jobs.job_service as js
import app.summary.doc_summary as ds
from app.main import app
from app.shared.security import get_current_user
from tests.fake_firestore import FakeFirestore, fake_transactional

UID = "test-user"


# ---------------------------------------------------------------- AI ปลอม

def _kind(messages):
    p = messages[-1]["content"]
    if "ถูกแบ่งอ่านเป็น" in p:
        return "reduce"
    if "ครูบรรณาธิการ" in p:
        return "single_sections"
    if "ผู้ช่วยสรุประดับอาจารย์" in p:
        return "single_overview"
    return "map"


def _pages_in(prompt):
    body = prompt.split("เนื้อหา:\n", 1)[-1]
    return [int(n) for n in re.findall(r"\[หน้า (\d+)\]", body)]


def _reduce_input(prompt):
    raw = prompt.split("บทสรุปย่อย:\n", 1)[1].split("\n\nตัวเลขดิบให้เลือก:", 1)[0]
    return json.loads(raw)


class FakeAI:
    """ตอบตามชนิด prompt · fail[kind] = จำนวนครั้งที่จะพังก่อนตอบได้ · fail_pages = ก้อนที่มีหน้านี้พังตลอด"""

    def __init__(self):
        self.calls = []          # [(kind, prompt)]
        self.fail = {}
        self.fail_pages = set()
        self.reduce_sections = None   # None = ส่งหัวข้อจากผล Map กลับไปตามเดิม
        self.map_pages = None         # ฟังก์ชัน (s, e) → (start, end) ที่ AI ตอบ
        self.reduce_reply = None      # ข้อความดิบแทนคำตอบ Reduce

    def __call__(self, messages, label):
        kind = _kind(messages)
        prompt = messages[-1]["content"]
        self.calls.append((kind, prompt))
        if self.fail.get(kind, 0) > 0:
            self.fail[kind] -= 1
            raise TimeoutError("AI ปลอมหมดเวลา")
        if kind == "map":
            pages = _pages_in(prompt)
            s, e = (min(pages), max(pages)) if pages else (None, None)
            if self.fail_pages & set(pages):
                raise TimeoutError("ก้อนนี้พังตลอด")
            if self.map_pages:
                s, e = self.map_pages(s, e)
            return json.dumps({
                "sections": [{"title": f"เรื่องหน้า {s}", "summary": f"สรุปหน้า {s}-{e}", "start": s, "end": e}],
                "key_points": [f"ประเด็นหน้า {s}"],
                "data_points": [{"label": f"จำนวนในหน้า {s}", "value": "4", "unit": "ข้อ"},
                                {"label": "CEO", "value": "Kwak Noh-Jung", "unit": ""}],
            }, ensure_ascii=False)
        if kind == "reduce":
            if self.reduce_reply is not None:
                return self.reduce_reply
            got = _reduce_input(prompt)
            sections = self.reduce_sections if self.reduce_sections is not None else got["sections"]
            return json.dumps({
                "overview": "ภาพรวมทั้งเล่ม",
                "key_points": [f"ประเด็น {i}" for i in range(20)],
                "sections": sections,
                "data_points": [{"label": "จำนวนบท", "value": "3", "unit": "บท"},
                                {"label": "ผู้เขียน", "value": "สมชาย", "unit": ""}],
            }, ensure_ascii=False)
        if kind == "single_sections":
            pages = _pages_in(prompt)
            s, e = (min(pages), max(pages)) if pages else (None, None)
            return json.dumps({"sections": [{"title": "เรื่องเดียว", "summary": "สรุป", "start": s, "end": e}]},
                              ensure_ascii=False)
        return json.dumps({"overview": "ภาพรวมสั้น", "key_points": ["ก", "ข", "ค", "ง", "จ"],
                           "data_points": [{"label": "ดาวเคราะห์", "value": "8", "unit": "ดวง"},
                                           {"label": "ชื่อ", "value": "พลูโต", "unit": ""}]},
                          ensure_ascii=False)

    def count(self, kind):
        return sum(1 for k, _ in self.calls if k == kind)

    def prompts(self, kind):
        return [p for k, p in self.calls if k == kind]


# ---------------------------------------------------------------- เอกสารทดสอบ

def _pdf_text(n_pages, chars_per_page=1200):
    return "\n\n".join(f"[หน้า {i}]\n" + (f"p{i} " + "ก" * chars_per_page)[:chars_per_page]
                       for i in range(1, n_pages + 1))


def _make_doc(text, source_type="pdf", raw="1-6, 7-14, 15-20"):
    plan = tc.plan_chunks(text, source_type, ask_ai=lambda p: raw)
    rec = dd.build_records(file_name="เล่ม.pdf", source_type=source_type, text=text, plan=plan)
    return dd.create_document(UID, rec)


@pytest.fixture
def env(monkeypatch):
    db = FakeFirestore()
    ai = FakeAI()
    monkeypatch.setattr(dd, "_get_db", lambda: db)
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    monkeypatch.setattr(ds, "_complete", ai)
    return db, ai


def _summarize(doc_id):
    """กดสรุป 1 ครั้ง แล้วรันงานเบื้องหลังจนจบ (ในเทสต์ทำต่อกันเลย)"""
    view, job_id = ds.start(UID, doc_id)
    if job_id:
        ds.run(UID, doc_id, job_id)
    return view, job_id


def _boxes(db, doc_id):
    return [s.to_dict() for s in
            db.collection("users").document(UID).collection("documents").document(doc_id)
            .collection("chunks").stream()]


# ---------------------------------------------------------------- เอกสารหลายก้อน

def test_multi_chunk_summary_map_then_reduce(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    view, job_id = _summarize(doc)
    assert view["job"]["status"] == "running" and job_id

    out = ds.get(UID, doc)
    assert out["job"]["status"] == "done" and out["job"]["errorCode"] is None
    assert ai.count("map") == 3 and ai.count("reduce") == 1
    assert out["overview"] == "ภาพรวมทั้งเล่ม"
    assert [(s["start"], s["end"]) for s in out["sections"]] == [(1, 6), (7, 14), (15, 20)]
    cover = dd.get_cover(UID, doc)
    assert cover["summaryState"] == "done" and cover["status"] == "active"


def test_map_results_are_stored_in_chunk_boxes(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    boxes = _boxes(db, doc)
    assert all(b["summary"] and b["summarizedAt"] for b in boxes)
    assert boxes[1]["summary"]["sections"][0] == {"title": "เรื่องหน้า 7", "summary": "สรุปหน้า 7-14",
                                                   "start": 7, "end": 14}
    assert boxes[1]["summary"]["keyPoints"] == ["ประเด็นหน้า 7"]


def test_data_points_numbers_only(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    out = ds.get(UID, doc)
    assert out["dataPoints"] == [{"label": "จำนวนบท", "value": "3", "unit": "บท"}]
    box = _boxes(db, doc)[0]
    assert all(d["value"][0].isdigit() for d in box["summary"]["dataPoints"])


def test_key_points_capped_by_budget(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    assert len(ds.get(UID, doc)["keyPoints"]) == 8     # เอกสารยาว: 6–8 ข้อ


def test_reduce_prompt_carries_budget_and_topic_table(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    p = ai.prompts("reduce")[0]
    assert "ไม่เกินประมาณ 5,000 ตัวอักษร" in p
    assert "  - หน้า 1–6 → ราว" in p and "  - หน้า 15–20 → ราว" in p
    sent = _reduce_input(p)
    assert sent["sections"][0]["start"] == 1 and sent["sections"][0]["end"] == 6


def test_map_prompt_gets_whole_chunk_text(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    p = sorted(ai.prompts("map"), key=lambda x: _pages_in(x)[0])[1]
    assert _pages_in(p) == list(range(7, 15))


# ---------------------------------------------------------------- พังแล้วลองใหม่

def test_map_failure_once_is_retried(env):
    db, ai = env
    ai.fail["map"] = 1
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    assert ds.get(UID, doc)["job"]["status"] == "done"
    assert ai.count("map") == 4


def test_map_chunk_failing_twice_fails_job_and_keeps_good_chunks(env):
    db, ai = env
    ai.fail_pages = {8}
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    out = ds.get(UID, doc)
    assert out["job"]["status"] == "error" and out["job"]["errorCode"] == "ai_failed"
    assert ai.count("reduce") == 0
    summaries = [b["summary"] is not None for b in _boxes(db, doc)]
    assert summaries == [True, False, True]
    assert dd.get_cover(UID, doc)["summaryState"] == "error"

    # กดใหม่: ทำแค่ก้อนที่พัง แล้วรวม
    ai.fail_pages = set()
    ai.calls.clear()
    _summarize(doc)
    assert ds.get(UID, doc)["job"]["status"] == "done"
    assert ai.count("map") == 1 and ai.count("reduce") == 1


def test_reduce_failing_twice_fails_job_without_raw_stitching(env):
    db, ai = env
    ai.fail["reduce"] = 2
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    out = ds.get(UID, doc)
    assert out["job"]["status"] == "error" and out["job"]["errorCode"] == "ai_failed"
    assert out["sections"] == [] and out["overview"] == ""     # ไม่เอาผลดิบมาต่อกัน
    assert ai.count("reduce") == 2

    ai.calls.clear()
    _summarize(doc)
    assert ds.get(UID, doc)["job"]["status"] == "done"
    assert ai.count("map") == 0 and ai.count("reduce") == 1     # ผล Map เก็บไว้แล้ว


def test_reduce_unusable_answer_counts_as_failure(env):
    db, ai = env
    ai.reduce_reply = "ไม่ใช่ JSON"
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    assert ds.get(UID, doc)["job"]["errorCode"] == "ai_failed"
    assert ai.count("reduce") == 2


def test_summary_runs_once_per_document(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    ai.calls.clear()
    view, job_id = _summarize(doc)
    assert job_id is None and ai.calls == []
    assert view["job"]["status"] == "done" and view["overview"] == "ภาพรวมทั้งเล่ม"


def test_click_while_running_does_not_start_second_job(env):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    first_view, first_job = ds.start(UID, doc)
    second_view, second_job = ds.start(UID, doc)
    assert first_job and second_job is None
    assert second_view["job"]["status"] == "running"


# ---------------------------------------------------------------- ด่านเรื่องหาย

def test_missing_topic_is_filled_from_map_result(env):
    db, ai = env
    ai.reduce_sections = [{"title": "ต้น", "summary": "ก", "start": 1, "end": 6},
                          {"title": "ท้าย", "summary": "ค", "start": 15, "end": 20}]
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    out = ds.get(UID, doc)
    assert [s["title"] for s in out["sections"]] == ["ต้น", "เรื่องหน้า 7", "ท้าย"]
    assert out["sections"][1]["summary"] == "สรุปหน้า 7-14"
    assert ai.count("reduce") == 1                        # ไม่เรียก AI เพิ่ม
    slot = db.collection("users").document(UID).collection("documents").document(doc) \
        .collection("slots").document("summary").get().to_dict()
    assert slot["filledRanges"] == [{"start": 7, "end": 14}]


def test_overlapping_range_counts_as_present(env):
    db, ai = env
    ai.reduce_sections = [{"title": "ต้น", "summary": "ก", "start": 1, "end": 8},
                          {"title": "ท้าย", "summary": "ค", "start": 15, "end": 20}]
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    assert [s["title"] for s in ds.get(UID, doc)["sections"]] == ["ต้น", "ท้าย"]


def test_sections_without_pages_are_kept_but_not_counted(env):
    db, ai = env
    ai.reduce_sections = [{"title": "ไม่มีหน้า", "summary": "ข"},
                          {"title": "ต้น", "summary": "ก", "start": 1, "end": 6},
                          {"title": "ท้าย", "summary": "ค", "start": 15, "end": 20}]
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    titles = [s["title"] for s in ds.get(UID, doc)["sections"]]
    assert "ไม่มีหน้า" in titles and "เรื่องหน้า 7" in titles


# ---------------------------------------------------------------- ช่วงหน้าที่ AI ใส่มา

def test_map_pages_clamped_and_swapped(env):
    db, ai = env
    ai.map_pages = lambda s, e: (e + 3, s - 2)        # กลับด้าน และเกินขอบก้อน
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    box = _boxes(db, doc)[1]
    sec = box["summary"]["sections"][0]
    assert (sec["start"], sec["end"]) == (7, 14)


def test_map_missing_pages_on_single_topic_chunk_uses_chunk_range(env):
    db, ai = env
    ai.map_pages = lambda s, e: (None, "ไม่รู้")
    doc = _make_doc(_pdf_text(20))
    _summarize(doc)
    sec = _boxes(db, doc)[2]["summary"]["sections"][0]
    assert (sec["start"], sec["end"]) == (15, 20)


def test_typed_text_gets_chunk_pseudo_page_range(env):
    db, ai = env
    ai.map_pages = lambda s, e: (99, 120)
    text = "\n\n".join(("ย่อหน้า %d " % i) + "ก" * 1400 for i in range(6))
    doc = _make_doc(text, source_type="text", raw="1-3, 4-6")
    _summarize(doc)
    secs = [b["summary"]["sections"][0] for b in _boxes(db, doc)]
    assert [(s["start"], s["end"]) for s in secs] == [(1, 3), (4, 6)]


# ---------------------------------------------------------------- เอกสารก้อนเดียว

def test_single_chunk_two_calls_with_raw_text(env):
    db, ai = env
    doc = _make_doc(_pdf_text(2), raw="x")        # 2 หน้า → ทางสำรอง 1 ก้อน
    _summarize(doc)
    out = ds.get(UID, doc)
    assert out["job"]["status"] == "done"
    assert ai.count("single_sections") == 1 and ai.count("single_overview") == 1
    assert ai.count("map") == 0 and ai.count("reduce") == 0
    p1 = ai.prompts("single_sections")[0]
    assert "[หน้า 1]\np1 " in p1 and "[หน้า 2]\np2 " in p1
    assert out["sections"] == [{"title": "เรื่องเดียว", "summary": "สรุป", "start": 1, "end": 2}]
    assert out["dataPoints"] == [{"label": "ดาวเคราะห์", "value": "8", "unit": "ดวง"}]


def test_single_chunk_uses_short_document_budget(env):
    db, ai = env
    doc = _make_doc(_pdf_text(2), raw="x")
    _summarize(doc)
    cover = dd.get_cover(UID, doc)
    budget = max(300, min(5000, round(cover["charCount"] / 4)))
    t = ds.P.targets(budget)
    assert f"{t.sections_budget:,} ตัวอักษร" in ai.prompts("single_sections")[0]
    assert len(ds.get(UID, doc)["keyPoints"]) == t.kp_max


def test_single_chunk_failure_twice_fails_job(env):
    db, ai = env
    ai.fail["single_sections"] = 2
    doc = _make_doc(_pdf_text(2), raw="x")
    _summarize(doc)
    out = ds.get(UID, doc)
    assert out["job"]["status"] == "error" and out["job"]["errorCode"] == "ai_failed"


# ---------------------------------------------------------------- เวลารอ AI

def test_complete_uses_summary_timeout(monkeypatch):
    seen = {}

    class R:
        usage = None
        choices = [type("C", (), {"message": type("M", (), {"content": "{}"})()})()]

    def fake_create_once(**kw):
        seen.update(kw)
        return R()

    monkeypatch.setattr(ds.ai_service, "create_once", fake_create_once)
    assert ds._complete([{"role": "user", "content": "x"}], "t") == "{}"
    assert seen["timeout"] == ds.settings.SUMMARY_AI_TIMEOUT
    assert seen["response_format"] == {"type": "json_object"}


# ---------------------------------------------------------------- API

@pytest.fixture
def client(env):
    app.dependency_overrides[get_current_user] = lambda: UID
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


def test_api_post_then_get(env, client):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    r = client.post(f"/documents/{doc}/summary")
    assert r.status_code == 200, r.text
    assert r.json()["job"]["status"] == "running"      # ตอบทันที ก่อนงานเสร็จ
    g = client.get(f"/documents/{doc}/summary")
    body = g.json()
    assert g.status_code == 200 and body["job"]["status"] == "done"
    assert "jobId" not in body["job"]
    assert set(body) == {"job", "overview", "keyPoints", "sections", "dataPoints"}
    assert body["sections"][0] == {"title": "เรื่องหน้า 1", "summary": "สรุปหน้า 1-6", "start": 1, "end": 6}


def test_api_get_before_summary(env, client):
    doc = _make_doc(_pdf_text(20))
    body = client.get(f"/documents/{doc}/summary").json()
    assert body == {"job": None, "overview": "", "keyPoints": [], "sections": [], "dataPoints": []}


def test_api_unknown_document_is_404(env, client):
    for r in (client.post("/documents/nope/summary"), client.get("/documents/nope/summary")):
        assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


def test_api_stale_job_reports_timeout(env, client):
    db, ai = env
    doc = _make_doc(_pdf_text(20))
    ds.start(UID, doc)                                 # จองแต่ไม่รัน (เหมือนเครื่องดับกลางงาน)
    slot = db.collection("users").document(UID).collection("documents").document(doc) \
        .collection("slots").document("summary")
    job = slot.get().to_dict()["job"]
    job["startedAt"] = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=11)
    slot.update({"job": job})
    body = client.get(f"/documents/{doc}/summary").json()
    assert body["job"]["status"] == "error" and body["job"]["errorCode"] == "job_timeout"
    assert dd.get_cover(UID, doc)["summaryState"] == "error"

    r = client.post(f"/documents/{doc}/summary")      # กดใหม่ได้
    assert r.json()["job"]["status"] == "running"
    assert client.get(f"/documents/{doc}/summary").json()["job"]["status"] == "done"


def test_old_routes_removed_new_routes_kept():
    """รอบ 4ค: ลบทางของหน้าเว็บเดิมแล้ว เหลือเฉพาะทางของหน้าเว็บใหม่"""
    paths = app.openapi()["paths"]
    for old in ("/summarize", "/quiz/topics", "/quiz/mcq", "/quiz/tf", "/qa", "/pdf/extract",
                "/notes/{file_id}", "/history/save", "/history/list", "/history/{item_id}",
                "/bank/questions", "/bank/quizzes", "/export/quizzes/{quiz_id}"):
        assert old not in paths, old
    for new in ("/documents", "/documents/{docId}/summary", "/documents/{docId}/quiz",
                "/documents/{docId}/qa", "/documents/{docId}/note", "/bank/sets",
                "/export/sets/{setId}"):
        assert new in paths, new


# ---------------------------------------------------------------- ไม่เขียนลงที่เก่า (2026-12-17)

class _OldDbRecorder:
    """แทนตัวต่อ Firestore เดิมใน app/db/firebase.py · จดทุกที่ที่มีคนเขียนผ่านตัวต่อนี้"""

    def __init__(self, path=(), writes=None):
        self.path = path
        self.writes = [] if writes is None else writes

    def collection(self, name):
        return _OldDbRecorder(self.path + (name,), self.writes)

    def document(self, doc_id=None):
        return _OldDbRecorder(self.path + (doc_id or "auto",), self.writes)

    def add(self, data):
        self.writes.append("/".join(self.path))

    def set(self, data, merge=False):
        self.writes.append("/".join(self.path))


def test_summary_writes_nothing_to_old_summaries_collection(env, monkeypatch):
    """สรุปเก็บใน slots/summary อย่างเดียว · ห้ามเขียนสำเนาลง users/{uid}/summaries (ที่เก่า ระบบใหม่ไม่อ่าน
    และลบเอกสารแล้วไม่หายตาม) ทั้งตอนสรุปสำเร็จและตอนพัง"""
    from app.db import firebase
    db, ai = env
    old = _OldDbRecorder()
    monkeypatch.setattr(firebase, "get_firestore_db", lambda: old)

    ok = _make_doc(_pdf_text(20))
    _summarize(ok)
    ai.fail["reduce"] = 2
    bad = _make_doc(_pdf_text(20))
    _summarize(bad)

    assert ds.get(UID, ok)["job"]["status"] == "done"
    assert ds.get(UID, bad)["job"]["status"] == "error"
    assert old.writes == []
