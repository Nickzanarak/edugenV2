from fastapi import APIRouter, Depends, HTTPException

from app.shared.security import get_current_user
from app.qa import doc_qa
from app.qa.models import DocQAIn, DocQAItemOut, DocQAListOut

doc_router = APIRouter()   # main.py ต่อด้วย prefix "/documents" (ทางเดิม /qa ลบแล้วรอบ 4ค)


# ---------- ถาม-ตอบแบบใหม่ที่จำบริบท (รอบ จ) ----------
# GET  /documents/{docId}/qa   ถาม-ตอบทุกข้อของเอกสาร เรียงเก่า → ใหม่
# POST /documents/{docId}/qa   {question} ถาม 1 ข้อ (คำขอเดียว ไม่ใช่งานเบื้องหลัง) · ไม่สำเร็จ = ไม่บันทึก
# error ตอบ {"detail": {"code": "...", "message": "..."}}

def _http(e: doc_qa.QAError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


@doc_router.get("/{docId}/qa", response_model=DocQAListOut)
def list_document_qa(docId: str, uid: str = Depends(get_current_user)):
    try:
        return doc_qa.list_items(uid, docId)
    except doc_qa.QAError as e:
        raise _http(e)


@doc_router.post("/{docId}/qa", response_model=DocQAItemOut)
def ask_document(docId: str, body: DocQAIn, uid: str = Depends(get_current_user)):
    if body.question is None:
        raise HTTPException(400, {"code": "bad_request", "message": "ต้องส่ง {question}"})
    try:
        return doc_qa.ask(uid, docId, body.question)
    except doc_qa.QAError as e:
        raise _http(e)
