from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.shared.security import get_current_user
from app.summary import doc_summary
from app.summary.models import DocSummaryOut

doc_router = APIRouter()   # main.py ต่อด้วย prefix "/documents" (ทางเดิม /summarize ลบแล้วรอบ 4ค)

# ---------- สรุปแบบใหม่ (รอบ ค) ----------
# POST /documents/{docId}/summary  กดสรุป: ตอบทันที แล้วทำต่อเบื้องหลัง · สรุปแล้วคืนผลเดิม · กำลังทำไม่เริ่มใหม่
# GET  /documents/{docId}/summary  หน้าเว็บถามทุก 2–3 วินาที จน job.status เป็น done หรือ error
# error ตอบ {"detail": {"code": "...", "message": "..."}} (not_found 404 · db_unavailable 503)

def _http(e: doc_summary.SummaryError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


@doc_router.post("/{docId}/summary", response_model=DocSummaryOut)
def start_document_summary(docId: str, background_tasks: BackgroundTasks,
                           uid: str = Depends(get_current_user)):
    try:
        view, job_id = doc_summary.start(uid, docId)
    except doc_summary.SummaryError as e:
        raise _http(e)
    if job_id:
        background_tasks.add_task(doc_summary.run, uid, docId, job_id)
    return view


@doc_router.get("/{docId}/summary", response_model=DocSummaryOut)
def get_document_summary(docId: str, uid: str = Depends(get_current_user)):
    try:
        return doc_summary.get(uid, docId)
    except doc_summary.SummaryError as e:
        raise _http(e)
