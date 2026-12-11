import datetime
from typing import List, Optional

from pydantic import BaseModel


class QAIn(BaseModel):
    context: str
    question: str


# ---------- ถาม-ตอบแบบใหม่ (รอบ จ) /documents/{docId}/qa ----------

class DocQAIn(BaseModel):
    """POST /documents/{docId}/qa · ส่งแค่คำถาม (บทสนทนาหลังบ้านอ่านจาก DB เอง)"""
    question: Optional[str] = None


class DocQAItemOut(BaseModel):
    """ถาม-ตอบ 1 ข้อที่บันทึกแล้ว · ไม่ส่ง standalone / pickedRanges / extraRanges / filledMissing"""
    id: str
    question: str
    answer: str
    source: str                   # "หน้า 3, 5" · "" = ไม่มีหน้า (ตอบไม่พบ / ข้อความพิมพ์เอง)
    createdAt: Optional[datetime.datetime] = None


class DocQAListOut(BaseModel):
    items: List[DocQAItemOut]     # เรียงเก่า → ใหม่
