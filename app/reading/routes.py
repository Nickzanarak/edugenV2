from fastapi import APIRouter, Depends, UploadFile, File, HTTPException

from app.shared.security import get_current_user
from app.reading.pdf_reader import PdfReadError, read_pdf_pages, join_labeled_pages

router = APIRouter()

# รหัสข้อผิดพลาด → รหัส HTTP ของประตูเก่า (ข้อความไทยเหมือนเดิม)
_HTTP_STATUS = {"pdf_lib_missing": 500}


#  (Backend ตรวจสอบไฟล์) สร้าง API แบบ POST ที่ path /extract (รวมกับ prefix ของ router จะกลายเป็น /pdf/extract)
#  ประตูเก่า: หน้าเว็บปัจจุบันยังใช้ · อัปโหลดแบบใหม่อยู่ที่ documents/
#  โค้ดอ่าน PDF จริงอยู่ที่ reading/pdf_reader.py
@router.post("/extract")
async def pdf_extract(
    pdf: UploadFile = File(...),           # รับไฟล์จากฟิลด์ชื่อ "pdf" ห้ามว่าง
    uid: str = Depends(get_current_user)): # ตรวจบัตรผ่านก่อน ถ้าผ่านจะได้ ID ของผู้ใช้

    # รับเฉพาะไฟล์ที่ลงท้ายด้วย .pdf (ไม่สนตัวพิมพ์เล็ก/ใหญ่)
    if not (pdf.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "รองรับเฉพาะไฟล์ .pdf เท่านั้น")

    try:
        raw = await pdf.read()
    except Exception:
        raise HTTPException(422, "ไม่สามารถเปิดไฟล์ PDF ได้")

    try:
        pages = await read_pdf_pages(raw)
    except PdfReadError as e:
        raise HTTPException(_HTTP_STATUS.get(e.code, 422), e.message)

    # ติดป้ายเลขหน้า ทิ้งหน้าว่าง ต่อกันเป็นก้อนเดียว แล้วทำความสะอาด
    text = join_labeled_pages(pages.page_texts)

    # ต่อกันแล้วไม่มีอะไรเลย = อ่านไม่ออกทั้งไฟล์
    if not text:
        raise HTTPException(422, "ไม่สามารถอ่านข้อความได้ (อาจเป็นไฟล์สแกน)")
    return {"text": text}  # ส่งกลับไปที่หน้าเว็บ แบบ JSON
