"""สถานะงาน (job) ใช้ร่วมระหว่างสรุป (รอบ ค) กับข้อสอบ (รอบ ง)

ทำไมต้องมี (ไฟล์ไอเดีย 06 · 01-db-design กฎ 24–27):
- Azure ตัดการเชื่อมต่อที่ 230 วินาที → กดแล้วตอบทันที ทำงานต่อเบื้องหลัง หน้าเว็บคอยถามทุก 2–3 วินาที
- กดซ้ำ / เปิด 2 แท็บ = ไม่เริ่มงานใหม่ (จองงานใน transaction)
- เครื่องรีสตาร์ตกลางงาน สถานะจะค้างที่ running → นานเกิน 10 นาที ถือว่าพัง กดใหม่ได้

งานเก็บเป็น map `job` ในช่องประจำ (slots/summary, slots/quiz):
  {jobId, status: running/done/error, startedAt, finishedAt, step, error, errorCode, ...ช่องเพิ่ม}
- jobId: งานเก่าที่ค้างแล้วมาเสร็จทีหลัง เขียนทับงานใหม่ไม่ได้ (เช็ก jobId ก่อนเขียนทุกครั้ง)
- ช่องเพิ่ม (extra) เช่น requested / added ของข้อสอบ
- เวลาในงานใช้เวลาของเครื่อง (ไว้เทียบ 10 นาที) เก็บเป็น Firestore timestamp เหมือนเวลาอื่น

เขียนเฉพาะช่องบนสุด (update ทั้ง map `job`) จึงได้ผลเหมือนกันทั้ง Firestore จริงและตัวปลอมในเทสต์
"""
import datetime
import traceback
import uuid
from dataclasses import dataclass
from typing import Callable, Dict, Optional, Tuple

from app.db import firebase

RUNNING, DONE, ERROR = "running", "done", "error"
STALE_AFTER = datetime.timedelta(minutes=10)

TIMEOUT_CODE = "job_timeout"
TIMEOUT_MESSAGE = "งานค้างนานเกิน 10 นาที (เครื่องอาจรีสตาร์ต) กดลองใหม่ได้"
FAILED_CODE = "job_failed"
FAILED_MESSAGE = "เกิดข้อผิดพลาดระหว่างทำงาน กดลองใหม่ได้"


class TargetMissing(Exception):
    """ไม่มีปกแฟ้ม (เอกสารถูกลบ หรือไม่ใช่ของผู้ใช้คนนี้)"""


class JobError(Exception):
    """งานพังแบบรู้สาเหตุ · code ให้หน้าเว็บแปลงเป็นข้อความ · message ให้ผู้ใช้อ่าน"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Claim:
    outcome: str   # "started" = เริ่มงานใหม่ · "running" = มีงานทำอยู่แล้ว · "done" = เสร็จแล้ว (งานทำครั้งเดียว)
    job: Dict      # งานปัจจุบัน
    slot: Dict     # ข้อมูลช่องประจำหลังจอง


def _transactional(fn):
    """ตัวห่อ transaction ของ Firestore (เทสต์แทนด้วย tests.fake_firestore.fake_transactional)"""
    if firebase.firestore is None:
        raise RuntimeError("ไม่มีไลบรารี Firestore")
    return firebase.firestore.transactional(fn)


def _now(now: Optional[datetime.datetime] = None) -> datetime.datetime:
    return now or datetime.datetime.now(datetime.timezone.utc)


def is_stale(job: Optional[Dict], now: Optional[datetime.datetime] = None) -> bool:
    """running นานเกิน 10 นาที"""
    if not job or job.get("status") != RUNNING or job.get("startedAt") is None:
        return False
    return _now(now) - job["startedAt"] > STALE_AFTER


def _in_transaction(db, fn):
    return _transactional(fn)(db.transaction())


# ---------------------------------------------------------------- จองงาน

def claim(db, slot_ref, *, once: bool, cover_ref=None, cover_field: Optional[str] = None,
          extra: Optional[Dict] = None, check: Optional[Callable[[Dict], None]] = None,
          now: Optional[datetime.datetime] = None) -> Claim:
    """อ่าน-เช็ก-เขียน `job` ใน transaction เดียว (กฎ 25)

    once=True (สรุป): เสร็จแล้วคืนของเดิม ไม่เริ่มใหม่ · once=False (ข้อสอบ): เสร็จแล้วเริ่มใหม่ได้
    cover_ref: ต้องมีปกแฟ้ม (ไม่มี = TargetMissing) · cover_field: ช่องบนปกที่ตามสถานะ (เช่น summaryState)
    check(ข้อมูลช่อง): ด่านก่อนเริ่มงานใหม่ (เช่น เพดานข้อสอบ) โยน error = ไม่เริ่ม ไม่เขียนอะไร
      อยู่ใน transaction เดียวกับการจอง จึงไม่มีงานอื่นแทรกระหว่างเช็กกับจอง
    """
    t = _now(now)

    def body(tx):
        cover = cover_ref.get(transaction=tx) if cover_ref is not None else None
        snap = slot_ref.get(transaction=tx)
        if cover is not None and not cover.exists:
            raise TargetMissing()
        data = snap.to_dict() or {}
        job = data.get("job")
        if job and job.get("status") == RUNNING and not is_stale(job, t):
            return Claim("running", job, data)
        if once and job and job.get("status") == DONE:
            return Claim("done", job, data)
        if check is not None:
            check(data)

        new_job = {
            "jobId": uuid.uuid4().hex,
            "status": RUNNING,
            "startedAt": t,
            "finishedAt": None,
            "step": None,
            "error": None,
            "errorCode": None,
            **(extra or {}),
        }
        if snap.exists:
            tx.update(slot_ref, {"job": new_job})
        else:
            tx.set(slot_ref, {"job": new_job})
        if cover_ref is not None and cover_field:
            tx.update(cover_ref, {cover_field: RUNNING})
        return Claim("started", new_job, {**data, "job": new_job})

    return _in_transaction(db, body)


# ---------------------------------------------------------------- อัปเดตระหว่างทำ / จบงาน

Apply = Callable[[Dict], Tuple[Optional[Dict], Optional[Dict], Optional[Dict]]]


def _close(db, slot_ref, job_id: str, *, status: str, apply: Optional[Apply], error: Optional[str],
           error_code: Optional[str], cover_ref, cover_field: Optional[str],
           now: Optional[datetime.datetime]) -> bool:
    """ปิดงาน (เสร็จ/พัง) ถ้างานใน DB ยังเป็นงานนี้และยัง running · คืน False ถ้าถูกงานใหม่แทนที่แล้ว

    apply(ข้อมูลช่องตอนนี้) → (ช่องที่จะเขียน, ช่องเพิ่มใน job, ช่องที่จะเขียนบนปก)
    คิดจากข้อมูลที่อ่านใน transaction เดียวกัน (ข้อสอบต้องต่อท้ายข้อเดิม ไม่ทับคำตอบที่ผู้ใช้เพิ่งเลือก)
    """
    t = _now(now)

    def body(tx):
        snap = slot_ref.get(transaction=tx)
        data = (snap.to_dict() or {}) if snap.exists else {}
        job = data.get("job")
        if not job or job.get("jobId") != job_id or job.get("status") != RUNNING:
            return False
        fields, job_extra, cover_extra = apply(data) if apply else (None, None, None)
        closed = {**job, **(job_extra or {}), "status": status, "finishedAt": t, "step": None,
                  "error": error, "errorCode": error_code}
        tx.update(slot_ref, {**(fields or {}), "job": closed})
        if cover_ref is not None:
            cover_updates = dict(cover_extra or {})
            if cover_field:
                cover_updates[cover_field] = status
            if cover_updates:
                tx.update(cover_ref, cover_updates)
        return True

    return _in_transaction(db, body)


def finish(db, slot_ref, job_id: str, result: Optional[Dict] = None, *, cover_ref=None,
           cover_field: Optional[str] = None, cover_extra: Optional[Dict] = None,
           now: Optional[datetime.datetime] = None) -> bool:
    """เขียนผล + status done ในครั้งเดียว (กฎ 24)"""
    return _close(db, slot_ref, job_id, status=DONE, apply=lambda _d: (result, None, cover_extra),
                  error=None, error_code=None, cover_ref=cover_ref, cover_field=cover_field, now=now)


def finish_with(db, slot_ref, job_id: str, apply: Apply, *, cover_ref=None,
                cover_field: Optional[str] = None, now: Optional[datetime.datetime] = None) -> bool:
    """เขียนผลแบบอ่าน-แก้-เขียน + status done ในครั้งเดียว (รอบ ง ข้อสอบ: ต่อท้ายข้อเดิม)"""
    return _close(db, slot_ref, job_id, status=DONE, apply=apply, error=None, error_code=None,
                  cover_ref=cover_ref, cover_field=cover_field, now=now)


def fail(db, slot_ref, job_id: str, code: str, message: str, *, cover_ref=None,
         cover_field: Optional[str] = None, now: Optional[datetime.datetime] = None) -> bool:
    """status error + ข้อความที่ผู้ใช้อ่านเข้าใจ (ไม่แตะปกแฟ้มช่องอื่น)"""
    return _close(db, slot_ref, job_id, status=ERROR, apply=None, error=message, error_code=code,
                  cover_ref=cover_ref, cover_field=cover_field, now=now)


def set_step(db, slot_ref, job_id: str, step: str) -> bool:
    """บอกขั้นที่กำลังทำ (เช่น map / reduce) ให้หน้ารอเดินตามจริง · ไม่บังคับ (02 §6.3)"""

    def body(tx):
        snap = slot_ref.get(transaction=tx)
        job = (snap.to_dict() or {}).get("job") if snap.exists else None
        if not job or job.get("jobId") != job_id or job.get("status") != RUNNING:
            return False
        tx.update(slot_ref, {"job": {**job, "step": step}})
        return True

    return _in_transaction(db, body)


def expire_if_stale(db, slot_ref, *, cover_ref=None, cover_field: Optional[str] = None,
                    now: Optional[datetime.datetime] = None) -> bool:
    """ถ้างาน running ค้างเกิน 10 นาที จดเป็นพัง (ให้ป้ายบนปกแฟ้มไม่ค้างที่ running)"""
    snap = slot_ref.get()
    job = (snap.to_dict() or {}).get("job") if snap.exists else None
    if not is_stale(job, now):
        return False
    return fail(db, slot_ref, job["jobId"], TIMEOUT_CODE, TIMEOUT_MESSAGE,
                cover_ref=cover_ref, cover_field=cover_field, now=now)


# ---------------------------------------------------------------- มุมมองของหน้าเว็บ

def view(job: Optional[Dict], now: Optional[datetime.datetime] = None) -> Optional[Dict]:
    """สถานะงานที่ส่งให้หน้าเว็บ: ไม่ส่ง jobId · running ค้างเกิน 10 นาที แสดงเป็น error job_timeout"""
    if not job:
        return None
    out = {k: v for k, v in job.items() if k != "jobId"}
    if is_stale(job, now):
        out.update(status=ERROR, step=None, error=TIMEOUT_MESSAGE, errorCode=TIMEOUT_CODE)
    return out


# ---------------------------------------------------------------- ตัวรันงานเบื้องหลัง

def run(db, slot_ref, job_id: str, work: Callable[[Callable[[str], None]], object], *, cover_ref=None,
        cover_field: Optional[str] = None, cover_extra: Optional[Dict] = None, label: str = "job") -> None:
    """รันงานเบื้องหลัง 1 งาน แล้วจดผลลง DB · ห้ามโยน error ออก (ไม่มีใครรอรับแล้ว)

    work(step) คืน dict ผลที่จะเขียนลงช่องประจำ หรือฟังก์ชัน apply แบบ finish_with (อ่าน-แก้-เขียน)
    เรียก step("map") เพื่อบอกขั้น
    พังแบบ JobError = ใช้รหัสของมัน · พังแบบอื่น = job_failed + ข้อความกลาง (รายละเอียดลง log)
    """
    def step(name: str) -> None:
        try:
            set_step(db, slot_ref, job_id, name)
        except Exception as e:  # บอกขั้นไม่สำเร็จไม่ใช่เหตุให้งานพัง
            print(f"[JOB] {label}: บันทึกขั้น {name} ไม่สำเร็จ: {type(e).__name__}: {e}", flush=True)

    try:
        result = work(step)
    except JobError as e:
        print(f"[JOB] {label} พัง: {e.code}: {e.message}", flush=True)
        _safe_fail(db, slot_ref, job_id, e.code, e.message, cover_ref, cover_field, label)
        return
    except Exception as e:
        print(f"[JOB] {label} พังไม่คาดคิด: {type(e).__name__}: {e}", flush=True)
        traceback.print_exc()
        _safe_fail(db, slot_ref, job_id, FAILED_CODE, FAILED_MESSAGE, cover_ref, cover_field, label)
        return

    try:
        if callable(result):
            closed = finish_with(db, slot_ref, job_id, result, cover_ref=cover_ref, cover_field=cover_field)
        else:
            closed = finish(db, slot_ref, job_id, result, cover_ref=cover_ref, cover_field=cover_field,
                            cover_extra=cover_extra)
        if not closed:
            print(f"[JOB] {label}: งานถูกแทนที่แล้ว ไม่เขียนผล", flush=True)
    except Exception as e:
        print(f"[JOB] {label}: เขียนผลไม่สำเร็จ: {type(e).__name__}: {e}", flush=True)
        _safe_fail(db, slot_ref, job_id, "save_failed", "บันทึกผลไม่สำเร็จ กดลองใหม่ได้",
                   cover_ref, cover_field, label)


def _safe_fail(db, slot_ref, job_id, code, message, cover_ref, cover_field, label) -> None:
    try:
        fail(db, slot_ref, job_id, code, message, cover_ref=cover_ref, cover_field=cover_field)
    except Exception as e:  # จดพังไม่ได้ (เช่น DB ล่ม) → ปล่อยให้ค้าง แล้ว 10 นาทีถือว่าพังเอง
        print(f"[JOB] {label}: จดสถานะพังไม่สำเร็จ: {type(e).__name__}: {e}", flush=True)
