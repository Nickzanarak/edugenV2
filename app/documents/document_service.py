"""สร้างเอกสาร 1 ชิ้น (รอบ ข): อ่านเนื้อหา → แบ่งก้อนครั้งเดียว → เขียนปกแฟ้ม + ท่อน + กล่องก้อน

"สร้างเอกสาร" กับ "สรุป" แยกกัน: ที่นี่ไม่สรุป (summaryState = "none")
"""
import asyncio
import time
from typing import Dict, List, Optional

from app.chunking.topic_chunker import plan_chunks
from app.db import documents as docs_db
from app.reading.pdf_reader import PdfReadError, read_pdf_pages, join_labeled_pages

# เพดานกันฐานข้อมูลพัง (เจ้าของตกลง 2026-12-09) · หน้าเว็บไม่บอกล่วงหน้า เตือนเฉพาะตอนเกิน
MAX_PDF_BYTES = 50 * 1024 * 1024
MAX_PDF_PAGES = 500
# ข้อความพิมพ์เอง: 500 หน้าจำลอง × 1,500 ตัวอักษร (เท่าเพดาน PDF · Claude ตัดสิน)
MAX_TEXT_CHARS = 750_000
TEXT_DEFAULT_NAME = "ข้อความที่พิมพ์"


class UploadError(Exception):
    """สร้างเอกสารไม่ได้ · code = รหัสสั้นให้หน้าเว็บแปลงเป็นข้อความไทย"""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _save(uid: str, *, file_name: str, source_type: str, text: str,
          vision_failed_pages: Optional[List[int]] = None) -> Dict:
    """แบ่งก้อน (เรียก AI 1–2 ครั้ง) แล้วเขียนลง Firestore · ทำงานแบบรอ ให้เรียกผ่าน to_thread"""
    t0 = time.perf_counter()
    plan = plan_chunks(text, source_type)
    t1 = time.perf_counter()
    records = docs_db.build_records(file_name=file_name, source_type=source_type, text=text,
                                    plan=plan, vision_failed_pages=vision_failed_pages)
    try:
        doc_id = docs_db.create_document(uid, records)
    except docs_db.DbUnavailable:
        raise UploadError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)
    except Exception as e:
        print(f"[DB] บันทึกเอกสารไม่สำเร็จ: {type(e).__name__}: {e}", flush=True)
        raise UploadError("save_failed", "บันทึกเอกสารไม่สำเร็จ", 500)
    t2 = time.perf_counter()
    print(f"[TIME] {'doc: chunk':<22} {t1 - t0:7.2f}s | {plan.method}, {len(plan.chunks)} ก้อน", flush=True)
    print(f"[TIME] {'doc: save':<22} {t2 - t1:7.2f}s | {records['cover']['partCount']} ท่อน", flush=True)
    cover = records["cover"]
    return {
        "docId": doc_id,
        "sourceType": source_type,
        "fileName": file_name,
        "pageCount": cover["pageCount"],
        "topicCount": cover["topicCount"],
        "chunkCount": cover["chunking"]["chunkCount"],
        "method": plan.method,
        "visionFailedPages": cover["visionFailedPages"],
    }


async def create_from_pdf(uid: str, file_name: str, raw: bytes) -> Dict:
    if not (file_name or "").lower().endswith(".pdf"):
        raise UploadError("not_pdf", "รองรับเฉพาะไฟล์ .pdf เท่านั้น", 400)
    if len(raw) > MAX_PDF_BYTES:
        raise UploadError("file_too_large", "ไฟล์ใหญ่เกิน 50 MB", 413)

    t0 = time.perf_counter()
    try:
        pages = await read_pdf_pages(raw, max_pages=MAX_PDF_PAGES)
    except PdfReadError as e:
        status = 413 if e.code == "too_many_pages" else (500 if e.code == "pdf_lib_missing" else 422)
        raise UploadError(e.code, e.message, status)
    text = join_labeled_pages(pages.page_texts)
    print(f"[TIME] {'doc: read pdf':<22} {time.perf_counter() - t0:7.2f}s | {pages.page_count} หน้า", flush=True)
    if not text:
        raise UploadError("pdf_no_text", "ไม่สามารถอ่านข้อความได้ (อาจเป็นไฟล์สแกน)", 422)

    return await asyncio.to_thread(_save, uid, file_name=file_name, source_type="pdf", text=text,
                                   vision_failed_pages=pages.vision_failed_pages)


async def create_from_text(uid: str, text: str, file_name: Optional[str] = None) -> Dict:
    if not (text or "").strip():
        raise UploadError("text_empty", "ไม่มีข้อความ", 422)
    if len(text) > MAX_TEXT_CHARS:
        raise UploadError("text_too_long", f"ข้อความยาวเกิน {MAX_TEXT_CHARS:,} ตัวอักษร", 413)
    name = (file_name or "").strip() or TEXT_DEFAULT_NAME
    # เก็บข้อความตามที่ผู้ใช้พิมพ์ ไม่ทำความสะอาดเพิ่ม (กฎ 12 · ไฟล์ไอเดีย 06)
    return await asyncio.to_thread(_save, uid, file_name=name, source_type="text", text=text)


# ---------------------------------------------------------------- อ่านปกแฟ้ม

_PUBLIC_FIELDS = ("fileName", "sourceType", "status", "pageCount", "charCount", "topicCount",
                  "summaryState", "visionFailedPages", "quizStats", "createdAt", "updatedAt")


def public_cover(doc_id: str, cover: Dict) -> Dict:
    """ปกแฟ้มส่วนที่หน้าเว็บใช้ (ไม่ส่ง textHash / aiRaw / partCount)"""
    out = {"docId": doc_id, **{k: cover.get(k) for k in _PUBLIC_FIELDS}}
    ch = cover.get("chunking") or {}
    out["chunking"] = {"method": ch.get("method"), "chunkCount": ch.get("chunkCount"),
                       "groups": ch.get("groups") or []}
    out["qaCount"] = cover.get("qaCount") or 0   # จำนวนถาม-ตอบ (รอบ จ · ไม่มีช่อง = ยังไม่เคยถาม)
    return out


def get_document(uid: str, doc_id: str) -> Dict:
    try:
        cover = docs_db.get_cover(uid, doc_id)
    except docs_db.DbUnavailable:
        raise UploadError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)
    if cover is None:
        raise UploadError("not_found", "ไม่พบเอกสาร", 404)
    return public_cover(doc_id, cover)
