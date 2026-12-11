"""ประตูเอกสารแบบใหม่ (รอบ ข)

POST /documents            สร้างเอกสาร 1 ชิ้น
  - PDF:            multipart/form-data ฟิลด์ `pdf`
  - ข้อความพิมพ์เอง: application/json `{"text": "...", "fileName": "..."}` (fileName ไม่ใส่ก็ได้)
    ทำไมไม่ใช้ฟอร์ม: ตัวรับฟอร์มของ FastAPI รับช่องข้อความได้ไม่เกิน 1 MB (ไทยราว 340,000 ตัวอักษร)
GET  /documents/{docId}    ปกแฟ้ม

GET    /documents?cursor=  รายการทีละ 30 (รอบ ฉ · 02 D2)
PATCH  /documents/{docId}  เปลี่ยนชื่อ {"fileName": "..."} (รอบ ฉ · D4)
DELETE /documents/{docId}  ลบทั้งกิ่ง (รอบ ฉ · D5)

error ตอบ {"detail": {"code": "...", "message": "..."}} หน้าเว็บแปลง code เป็นข้อความไทยเอง
"""
from typing import Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from starlette.datastructures import UploadFile

from app.documents import document_service as svc
from app.documents.models import DocumentCreated, DocumentListOut, DocumentRenamed
from app.shared.security import get_current_user

router = APIRouter()

_BODY_DOC = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {"type": "object", "required": ["pdf"],
                           "properties": {"pdf": {"type": "string", "format": "binary"}}}
            },
            "application/json": {
                "schema": {"type": "object", "required": ["text"],
                           "properties": {"text": {"type": "string"}, "fileName": {"type": "string"}}}
            },
        },
    }
}


def _http(e: svc.UploadError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


def _bad(message: str) -> HTTPException:
    return HTTPException(400, {"code": "bad_request", "message": message})


@router.post("", response_model=DocumentCreated, openapi_extra=_BODY_DOC)
async def create_document(request: Request, uid: str = Depends(get_current_user)):
    ctype = (request.headers.get("content-type") or "").lower()
    try:
        if ctype.startswith("multipart/form-data"):
            form = await request.form(max_files=1, max_fields=5)
            pdf = form.get("pdf")
            if not isinstance(pdf, UploadFile):
                raise _bad("ไม่มีไฟล์ในฟิลด์ pdf")
            # เช็กขนาดก่อนอ่านทั้งไฟล์ (ถ้ารู้ขนาด) แล้ว service เช็กซ้ำหลังอ่าน
            if pdf.size is not None and pdf.size > svc.MAX_PDF_BYTES:
                raise svc.UploadError("file_too_large", "ไฟล์ใหญ่เกิน 50 MB", 413)
            raw = await pdf.read()
            return await svc.create_from_pdf(uid, pdf.filename or "", raw)

        if ctype.startswith("application/json"):
            try:
                body = await request.json()
            except Exception:
                raise _bad("JSON ไม่ถูกต้อง")
            if not isinstance(body, dict) or not isinstance(body.get("text"), str):
                raise _bad("ต้องมีช่อง text เป็นข้อความ")
            name = body.get("fileName")
            return await svc.create_from_text(uid, body["text"], name if isinstance(name, str) else None)

        raise _bad("ส่งไฟล์ PDF แบบ multipart/form-data หรือข้อความแบบ JSON")
    except svc.UploadError as e:
        raise _http(e)


@router.get("", response_model=DocumentListOut)
def list_documents(cursor: Optional[str] = None, uid: str = Depends(get_current_user)):
    try:
        return svc.list_documents(uid, cursor)
    except svc.UploadError as e:
        raise _http(e)


@router.get("/{docId}")
def get_document(docId: str, uid: str = Depends(get_current_user)):
    try:
        return svc.get_document(uid, docId)
    except svc.UploadError as e:
        raise _http(e)


@router.patch("/{docId}", response_model=DocumentRenamed)
def rename_document(docId: str, body=Body(..., examples=[{"fileName": "ชื่อใหม่"}]),
                    uid: str = Depends(get_current_user)):
    if not isinstance(body, dict) or "fileName" not in body:
        raise _bad("ต้องมีช่อง fileName")
    try:
        return svc.rename_document(uid, docId, body["fileName"])
    except svc.UploadError as e:
        raise _http(e)


@router.delete("/{docId}")
def delete_document(docId: str, uid: str = Depends(get_current_user)):
    try:
        return svc.delete_document(uid, docId)
    except svc.UploadError as e:
        raise _http(e)
