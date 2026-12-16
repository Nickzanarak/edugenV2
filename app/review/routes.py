from typing import Any

from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException

from app.shared.security import get_current_user
from app.review import review_service
from app.review.models import ReviewOut, ReviewRangeOut

# ---------- ข้อทบทวน (05-plan07 ข้อ 5.7) · main.py ต่อด้วย prefix "/documents" ----------
# GET   /documents/{docId}/review                 สถานะงาน + ทุกช่วงที่มีข้อทบทวน (หน้าเว็บถามซ้ำตอนมีงาน)
# POST  /documents/{docId}/review/jobs            กดทบทวน {chunk} ตอบทันที ทำต่อเบื้องหลัง
# PATCH /documents/{docId}/review/{chunk}/draft   บันทึกคำตอบที่เลือก {qid: คำตอบ | null} ก่อนตรวจครั้งแรก
# POST  /documents/{docId}/review/{chunk}/check   ตรวจครั้งแรก (จากคำตอบที่บันทึกไว้) → รายการของช่วง
# POST  /documents/{docId}/review/{chunk}/retry   ตอบปรนัยใหม่ 1 ข้อ {qid, answer} → รายการของช่วง
# error ตอบ {"detail": {"code": "...", "message": "..."}}
doc_router = APIRouter()


def _http(e: review_service.ReviewError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


@doc_router.get("/{docId}/review", response_model=ReviewOut)
def get_review(docId: str, uid: str = Depends(get_current_user)):
    try:
        return review_service.get(uid, docId)
    except review_service.ReviewError as e:
        raise _http(e)


@doc_router.post("/{docId}/review/jobs", response_model=ReviewOut)
def start_review(docId: str, background_tasks: BackgroundTasks, body: Any = Body(...),
                 uid: str = Depends(get_current_user)):
    try:
        view, job_id, chunk = review_service.start(uid, docId, body)
    except review_service.ReviewError as e:
        raise _http(e)
    if job_id:
        background_tasks.add_task(review_service.run, uid, docId, job_id, chunk)
    return view


@doc_router.patch("/{docId}/review/{chunk}/draft")
def save_review_draft(docId: str, chunk: int, body: Any = Body(...), uid: str = Depends(get_current_user)):
    try:
        review_service.save_draft(uid, docId, chunk, body)
    except review_service.ReviewError as e:
        raise _http(e)
    return {"ok": True}


@doc_router.post("/{docId}/review/{chunk}/check", response_model=ReviewRangeOut)
def check_review(docId: str, chunk: int, uid: str = Depends(get_current_user)):
    try:
        return review_service.check(uid, docId, chunk)
    except review_service.ReviewError as e:
        raise _http(e)


@doc_router.post("/{docId}/review/{chunk}/retry", response_model=ReviewRangeOut)
def retry_review(docId: str, chunk: int, body: Any = Body(...), uid: str = Depends(get_current_user)):
    try:
        if not isinstance(body, dict) or not isinstance(body.get("qid"), str) \
                or not isinstance(body.get("answer"), str):
            raise review_service.ReviewError("bad_request", "ต้องส่ง {qid, answer}", 400)
        return review_service.retry(uid, docId, chunk, body["qid"], body["answer"])
    except review_service.ReviewError as e:
        raise _http(e)
