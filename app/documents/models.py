from typing import List

from pydantic import BaseModel


class DocumentCreated(BaseModel):
    """ผลของ POST /documents"""
    docId: str
    sourceType: str           # "pdf" / "text"
    fileName: str
    pageCount: int            # PDF = หน้าที่มีข้อความ · text = หน้าจำลอง (หน้าเว็บไม่โชว์)
    topicCount: int           # "แบ่งได้ N เรื่อง"
    chunkCount: int
    method: str               # "topic" / "fallback"
    visionFailedPages: List[int]  # หน้าที่มีรูปแต่ AI อ่านรูปไม่สำเร็จ (ลองแล้ว 2 ครั้ง) · หน้าเว็บเตือนได้
