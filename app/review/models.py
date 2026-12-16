from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel

from app.jobs.models import JobOut


class ReviewQuestionOut(BaseModel):
    """ข้อทบทวน 1 ข้อ (ไม่ส่ง sourceChunk / sourcePages แบบเดียวกับข้อสอบหลัก)"""
    qid: str
    type: str                            # mcq / tf
    question: str
    choices: Optional[List[str]] = None  # หลังสลับแล้ว · ถูก/ผิด = None
    answer: str                          # ก–ฉ หลังสลับ / true / false
    explain: str = ""
    draft: Optional[str] = None          # คำตอบที่เลือกไว้ก่อนกดตรวจครั้งแรก
    tries: List[str] = []                # คำตอบที่ตรวจแล้ว เรียงตามเวลา · ว่าง = ยังไม่ตรวจ


class ReviewRangeOut(BaseModel):
    """ข้อทบทวนของ 1 ช่วง (05-plan07 ข้อ 5.6)"""
    chunk: int
    label: str                           # "หน้า 12-18" · ข้อความพิมพ์เอง "ส่วนที่ 3"
    topics: List[str] = []
    moreTopics: bool = False
    requested: int
    got: int
    difficulty: str
    choices: int
    questions: List[ReviewQuestionOut] = []
    firstTryCorrect: Optional[int] = None
    status: str                          # open / done
    createdAt: Optional[datetime] = None
    finishedAt: Optional[datetime] = None


class ReviewOut(BaseModel):
    """GET /documents/{docId}/review · job มี chunk / requested / added"""
    job: Optional[JobOut] = None
    ranges: Dict[str, ReviewRangeOut] = {}
