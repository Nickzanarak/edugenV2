"""เทสต์สถานะงาน (app/jobs/job_service.py) · Firestore ปลอม · ไม่เสียเงิน

กติกาจาก 01-db-design กฎ 24–27:
- กดแล้วจดงาน "running" ทันที · กดซ้ำตอนยังทำอยู่ ไม่เริ่มงานใหม่
- "running" นานเกิน 10 นาที = พัง กดใหม่ได้
- สรุปทำครั้งเดียว (once): เสร็จแล้วคืนของเดิม · ข้อสอบกดเพิ่มได้เรื่อย ๆ
"""
import datetime
import threading

import pytest

import app.jobs.job_service as js
from tests.fake_firestore import FakeFirestore, fake_transactional

UTC = datetime.timezone.utc
T0 = datetime.datetime(2026, 12, 10, 9, 0, 0, tzinfo=UTC)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    fake = FakeFirestore()
    cover = fake.collection("users").document("test-u").collection("documents").document("d1")
    cover.set({"fileName": "a.pdf", "summaryState": "none", "status": "draft"})
    return fake


def _cover(db):
    return db.collection("users").document("test-u").collection("documents").document("d1")


def _slot(db):
    return _cover(db).collection("slots").document("summary")


def _claim(db, now=T0, **kw):
    kw.setdefault("once", True)
    return js.claim(db, _slot(db), cover_ref=_cover(db), cover_field="summaryState", now=now, **kw)


# ---------- จองงาน ----------

def test_claim_on_empty_slot_starts_running_job(db):
    c = _claim(db)
    assert c.outcome == "started"
    job = _slot(db).get().to_dict()["job"]
    assert job["status"] == "running" and job["startedAt"] == T0
    assert job["finishedAt"] is None and job["step"] is None
    assert job["error"] is None and job["errorCode"] is None
    assert job["jobId"] == c.job["jobId"] and len(job["jobId"]) >= 8
    assert _cover(db).get().to_dict()["summaryState"] == "running"


def test_second_click_while_running_does_not_start_new_job(db):
    first = _claim(db)
    second = _claim(db, now=T0 + datetime.timedelta(minutes=3))
    assert second.outcome == "running"
    assert second.job["jobId"] == first.job["jobId"]
    assert _slot(db).get().to_dict()["job"]["startedAt"] == T0


def test_running_over_10_minutes_counts_as_dead_and_can_restart(db):
    first = _claim(db)
    later = _claim(db, now=T0 + datetime.timedelta(minutes=10, seconds=1))
    assert later.outcome == "started"
    assert later.job["jobId"] != first.job["jobId"]


def test_exactly_10_minutes_is_still_running(db):
    _claim(db)
    again = _claim(db, now=T0 + datetime.timedelta(minutes=10))
    assert again.outcome == "running"


def test_once_job_done_returns_existing_result(db):
    c = _claim(db)
    js.finish(db, _slot(db), c.job["jobId"], {"overview": "เดิม"}, cover_ref=_cover(db),
              cover_field="summaryState", now=T0)
    again = _claim(db, now=T0 + datetime.timedelta(hours=5))
    assert again.outcome == "done"
    assert again.slot["overview"] == "เดิม"
    assert _slot(db).get().to_dict()["job"]["jobId"] == c.job["jobId"]


def test_repeatable_job_done_starts_again(db):
    c = _claim(db, once=False)
    js.finish(db, _slot(db), c.job["jobId"], {}, now=T0)
    again = _claim(db, once=False, now=T0 + datetime.timedelta(seconds=5))
    assert again.outcome == "started" and again.job["jobId"] != c.job["jobId"]


def test_claim_after_error_starts_again(db):
    c = _claim(db)
    js.fail(db, _slot(db), c.job["jobId"], "ai_failed", "AI ไม่ตอบ", cover_ref=_cover(db),
            cover_field="summaryState", now=T0)
    again = _claim(db, now=T0 + datetime.timedelta(seconds=30))
    assert again.outcome == "started"
    job = _slot(db).get().to_dict()["job"]
    assert job["status"] == "running" and job["error"] is None and job["errorCode"] is None


def test_claim_without_document_raises_and_writes_nothing(db):
    missing = db.collection("users").document("test-u").collection("documents").document("nope")
    slot = missing.collection("slots").document("summary")
    with pytest.raises(js.TargetMissing):
        js.claim(db, slot, once=True, cover_ref=missing, cover_field="summaryState", now=T0)
    assert not slot.get().exists and not missing.get().exists


def test_claim_keeps_extra_fields_in_job(db):
    c = _claim(db, once=False, extra={"requested": 5, "added": 0})
    job = _slot(db).get().to_dict()["job"]
    assert job["requested"] == 5 and job["added"] == 0 and c.job["requested"] == 5


def test_claim_keeps_other_slot_fields(db):
    _slot(db).set({"questions": [{"qid": "a"}]})
    _claim(db, once=False)
    assert _slot(db).get().to_dict()["questions"] == [{"qid": "a"}]


def test_many_clicks_at_once_start_only_one_job(db):
    outcomes = []
    barrier = threading.Barrier(8)

    def click():
        barrier.wait()
        outcomes.append(_claim(db).outcome)

    threads = [threading.Thread(target=click) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(outcomes) == ["running"] * 7 + ["started"]


# ---------- เขียนผล ----------

def test_finish_writes_result_and_done(db):
    c = _claim(db)
    ok = js.finish(db, _slot(db), c.job["jobId"], {"overview": "ภาพรวม", "sections": []},
                   cover_ref=_cover(db), cover_field="summaryState",
                   cover_extra={"status": "active"}, now=T0 + datetime.timedelta(seconds=40))
    assert ok is True
    slot = _slot(db).get().to_dict()
    assert slot["overview"] == "ภาพรวม"
    assert slot["job"]["status"] == "done"
    assert slot["job"]["finishedAt"] == T0 + datetime.timedelta(seconds=40)
    assert slot["job"]["startedAt"] == T0
    cover = _cover(db).get().to_dict()
    assert cover["summaryState"] == "done" and cover["status"] == "active"


def test_finish_from_superseded_job_writes_nothing(db):
    old = _claim(db)
    new = _claim(db, now=T0 + datetime.timedelta(minutes=11))
    ok = js.finish(db, _slot(db), old.job["jobId"], {"overview": "ของงานเก่า"},
                   cover_ref=_cover(db), cover_field="summaryState", now=T0 + datetime.timedelta(minutes=12))
    assert ok is False
    slot = _slot(db).get().to_dict()
    assert "overview" not in slot
    assert slot["job"]["jobId"] == new.job["jobId"] and slot["job"]["status"] == "running"
    assert _cover(db).get().to_dict()["summaryState"] == "running"


def test_fail_writes_error_code_and_message(db):
    c = _claim(db)
    ok = js.fail(db, _slot(db), c.job["jobId"], "ai_failed", "AI ไม่ตอบกลับ",
                 cover_ref=_cover(db), cover_field="summaryState", now=T0 + datetime.timedelta(seconds=9))
    assert ok is True
    job = _slot(db).get().to_dict()["job"]
    assert job["status"] == "error" and job["errorCode"] == "ai_failed"
    assert job["error"] == "AI ไม่ตอบกลับ" and job["finishedAt"] == T0 + datetime.timedelta(seconds=9)
    assert _cover(db).get().to_dict()["summaryState"] == "error"


def test_fail_from_superseded_job_writes_nothing(db):
    old = _claim(db)
    _claim(db, now=T0 + datetime.timedelta(minutes=11))
    assert js.fail(db, _slot(db), old.job["jobId"], "x", "y", now=T0) is False
    assert _slot(db).get().to_dict()["job"]["status"] == "running"


def test_set_step_only_for_own_running_job(db):
    c = _claim(db)
    assert js.set_step(db, _slot(db), c.job["jobId"], "map") is True
    assert _slot(db).get().to_dict()["job"]["step"] == "map"
    assert js.set_step(db, _slot(db), "someone-else", "reduce") is False
    assert _slot(db).get().to_dict()["job"]["step"] == "map"


def test_finish_clears_step(db):
    c = _claim(db)
    js.set_step(db, _slot(db), c.job["jobId"], "reduce")
    js.finish(db, _slot(db), c.job["jobId"], {}, now=T0)
    assert _slot(db).get().to_dict()["job"]["step"] is None


# ---------- มุมมองของหน้าเว็บ ----------

def test_view_hides_job_id_and_keeps_fields():
    job = {"jobId": "abc", "status": "running", "startedAt": T0, "finishedAt": None,
           "step": "map", "error": None, "errorCode": None, "requested": 5}
    v = js.view(job, now=T0 + datetime.timedelta(minutes=1))
    assert "jobId" not in v
    assert v["status"] == "running" and v["step"] == "map" and v["requested"] == 5


def test_view_of_stale_running_job_is_timeout_error():
    job = {"jobId": "abc", "status": "running", "startedAt": T0, "finishedAt": None,
           "step": "reduce", "error": None, "errorCode": None}
    v = js.view(job, now=T0 + datetime.timedelta(minutes=11))
    assert v["status"] == "error" and v["errorCode"] == "job_timeout" and v["error"]


def test_view_of_no_job_is_none():
    assert js.view(None) is None


def test_expire_if_stale_writes_timeout_error(db):
    _claim(db)
    js.expire_if_stale(db, _slot(db), cover_ref=_cover(db), cover_field="summaryState",
                       now=T0 + datetime.timedelta(minutes=15))
    job = _slot(db).get().to_dict()["job"]
    assert job["status"] == "error" and job["errorCode"] == "job_timeout"
    assert _cover(db).get().to_dict()["summaryState"] == "error"


def test_expire_if_stale_leaves_fresh_job_alone(db):
    _claim(db)
    js.expire_if_stale(db, _slot(db), cover_ref=_cover(db), cover_field="summaryState",
                       now=T0 + datetime.timedelta(minutes=2))
    assert _slot(db).get().to_dict()["job"]["status"] == "running"
    assert _cover(db).get().to_dict()["summaryState"] == "running"


# ---------- ตัวรันงานเบื้องหลัง ----------

def _run(db, job_id, work):
    js.run(db, _slot(db), job_id, work, cover_ref=_cover(db), cover_field="summaryState",
           cover_extra={"status": "active"})


def test_run_success_writes_result(db):
    c = _claim(db)
    _run(db, c.job["jobId"], lambda step: {"overview": "สรุปแล้ว"})
    slot = _slot(db).get().to_dict()
    assert slot["job"]["status"] == "done" and slot["overview"] == "สรุปแล้ว"
    assert _cover(db).get().to_dict()["status"] == "active"


def test_run_reports_steps_while_working(db):
    c = _claim(db)
    seen = []

    def work(step):
        step("map")
        seen.append(_slot(db).get().to_dict()["job"]["step"])
        step("reduce")
        seen.append(_slot(db).get().to_dict()["job"]["step"])
        return {}

    _run(db, c.job["jobId"], work)
    assert seen == ["map", "reduce"]


def test_run_job_error_keeps_its_code(db):
    c = _claim(db)

    def work(step):
        raise js.JobError("ai_failed", "AI ไม่ตอบกลับ")

    _run(db, c.job["jobId"], work)
    job = _slot(db).get().to_dict()["job"]
    assert job["status"] == "error" and job["errorCode"] == "ai_failed" and job["error"] == "AI ไม่ตอบกลับ"
    assert _cover(db).get().to_dict()["status"] == "draft"


def test_run_unexpected_crash_becomes_job_failed(db):
    c = _claim(db)

    def work(step):
        raise ZeroDivisionError("พัง")

    _run(db, c.job["jobId"], work)   # ห้ามโยน error ออกมา (งานเบื้องหลังไม่มีใครรับ)
    job = _slot(db).get().to_dict()["job"]
    assert job["status"] == "error" and job["errorCode"] == "job_failed"
    assert "ZeroDivisionError" not in job["error"]   # ข้อความให้ผู้ใช้อ่าน ไม่ใช่ข้อความโปรแกรม
