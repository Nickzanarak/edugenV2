import datetime
from typing import List, Optional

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


class QuizStatsOut(BaseModel):
    questionCount: int = 0
    submitCount: int = 0
    lastScore: Optional[int] = None
    lastTotal: Optional[int] = None


class DocumentListItem(BaseModel):
    """1 แถวในรายการเอกสาร (02 D2 · รอบ ฉ)"""
    docId: str
    fileName: str
    sourceType: str           # "pdf" / "text"
    status: str               # "draft" = ยังไม่ได้ใช้ · "active"
    pageCount: int
    topicCount: int           # "แบ่งได้ N เรื่อง"
    summaryState: str         # none / running / done / error
    quizStats: QuizStatsOut
    qaCount: int              # ใช้ในป๊อปอัปลบ "ถาม-ตอบ N ข้อ"
    hasNote: bool
    createdAt: Optional[datetime.datetime] = None
    updatedAt: Optional[datetime.datetime] = None


class DocumentListOut(BaseModel):
    items: List[DocumentListItem]
    nextCursor: Optional[str] = None   # ส่งกลับมาใน ?cursor= เพื่อ "ดูเพิ่ม" · None = หมดแล้ว


class DocumentRenamed(BaseModel):
    docId: str
    fileName: str
