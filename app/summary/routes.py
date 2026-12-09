from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.shared.security import get_current_user
from app.shared.schemas import ContextIn
from app.summary import doc_summary
from app.summary.models import DocSummaryOut, SummarizeOut
from app.summary.summarize_service import SummarizeService

router = APIRouter()       # ทางเดิม /summarize (หน้าเว็บตอนนี้ยังใช้ · ห้ามแก้)
doc_router = APIRouter()   # ทางใหม่ (รอบ ค) main.py ต่อด้วย prefix "/documents"

# รับคำขอแบบ POST ที่ /summarize   "" = ไม่ต่อท้ายอะไรเพิ่ม เพราะ main.py ตั้ง prefix "/summarize" ไว้แล้ว  response_model = คำตอบที่ส่งกลับไปจะมีหน้าตาแบบ SummarizeOut
@router.post("", response_model=SummarizeOut)
def summarize(
        body: ContextIn,                       # แกะ JSON ที่หน้าเว็บส่งมา
        uid: str = Depends(get_current_user)): # ตรวจบัตรล็อกอินก่อน ถ้าผ่านจะได้ ID ผู้ใช้มา
    return SummarizeService.summarize(body.context or "", uid) # ส่งต่อให้ SummarizeService (ถ้า context ว่าง ใช้ "" แทน)

#Ex
#   { "overview": "หัวใจเป็นอวัยวะที่สูบฉีดเลือด...",
#     "key_points": ["หัวใจมี 4 ห้อง", "..."],
#     "sections": [{"title": "โครงสร้างหัวใจ", "summary": "..."}],
#     "data_points": [{"label": "อัตราการเต้นปกติ", "value": "60-100", "unit": "ครั้ง/นาที"}] }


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
