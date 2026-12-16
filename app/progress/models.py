import datetime
from typing import List, Optional

from pydantic import BaseModel


class ProgressTotals(BaseModel):
    books: int = 0        # เล่มที่ส่งข้อสอบแล้ว
    score: int = 0        # ผลรวม lastScore
    total: int = 0        # ผลรวม lastTotal
    pending: int = 0      # ผลรวม reviewPending (ช่วงที่พลาดและยังทบทวนไม่เสร็จ)


class NeedReviewOut(BaseModel):
    docId: str
    fileName: str
    lastScore: Optional[int] = None
    lastTotal: Optional[int] = None
    pending: int
    updatedAt: Optional[datetime.datetime] = None


class ProgressBookOut(BaseModel):
    docId: str
    fileName: str
    sourceType: str
    lastScore: Optional[int] = None
    lastTotal: Optional[int] = None
    submitCount: int
    trend: Optional[str] = None       # "up" / "down" / None (เทียบรอบทำทั้งชุด 2 ครั้งล่าสุด)
    updatedAt: Optional[datetime.datetime] = None


class ProgressOut(BaseModel):
    """GET /progress (05-plan07 ข้อ 6.2)"""
    totals: ProgressTotals
    needReview: List[NeedReviewOut] = []
    books: List[ProgressBookOut] = []
