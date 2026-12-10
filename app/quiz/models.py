from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List, Optional, Union

from pydantic import BaseModel

from app.jobs.models import JobOut


class ExcludeItem(BaseModel):
    """ข้อสอบที่มีอยู่แล้ว ส่งมาเพื่อกันไม่ให้ออกข้อซ้ำ
    ส่งเฉลยมาด้วยจะช่วยให้ AI ตัดสินได้แม่นขึ้นว่าข้อใหม่ซ้ำของเดิมจริงไหม
    """
    question: str
    answer: Optional[str] = None


class QuizIn(BaseModel):
    context: str
    n: int = 5
    # รับได้ทั้งแบบเดิม (ข้อความล้วน) และแบบใหม่ (คำถาม + เฉลย)
    exclude: Optional[List[Union[str, ExcludeItem]]] = None
    topics: Optional[List[str]] = None
    difficulty: Optional[str] = "medium"
    choices_count: Optional[int] = 4
    # "source" = ถามจากเนื้อหา (ค่าเริ่มต้น) | "applied" = ประยุกต์
    mode: Optional[str] = "source"


class TopicsOut(BaseModel):
    topics: List[str]


# ---------------------------------------------------------------- ข้อสอบแบบใหม่ (รอบ ง · /documents/{docId}/quiz)

class DocQuizQuestionOut(BaseModel):
    """ข้อสอบ 1 ข้อที่ส่งให้หน้าเว็บ (ไม่ส่ง base / sourceChunk / sourcePages · 02 §6.2 X1)"""
    qid: str
    type: str                          # mcq / tf
    question: str
    choices: Optional[List[str]] = None  # หลังสลับแล้ว · ถูก/ผิด = None
    answer: str                        # ก–ฉ หลังสลับ / true / false
    explain: str = ""
    userAnswer: Optional[str] = None
    lockedAt: Optional[int] = None     # ล็อกในการส่งครั้งที่เท่าไร · None = ยังแก้ได้
    difficulty: str
    mode: str                          # source / applied


class DocQuizSubmitOut(BaseModel):
    no: int
    at: datetime
    score: int
    total: int
    answers: Dict[str, Optional[str]] = {}


class DocQuizOut(BaseModel):
    """GET /documents/{docId}/quiz · job มี requested / added / type / mode / difficulty / choices"""
    job: Optional[JobOut] = None
    questions: List[DocQuizQuestionOut] = []
    submits: List[DocQuizSubmitOut] = []


class SubmitResultOut(BaseModel):
    no: int
    score: int
    total: int


# ---------------------------------------------------------------- ใช้ภายในงานออกข้อสอบ (ไม่ใช่ API)

@dataclass(frozen=True)
class QuizRequest:
    """คำขอออกข้อสอบ 1 ครั้ง (ผ่านการตรวจแล้ว)"""
    type: str          # mcq / tf
    mode: str          # source / applied
    difficulty: str    # easy / medium / hard
    choices: int       # 4–6 (ปรนัย)
    count: int         # 1–15


@dataclass
class GenInput:
    """ของที่ตัวออกข้อสอบได้รับ (อ่านจาก DB แล้ว)"""
    req: QuizRequest
    cover: Dict
    boxes: List[Dict]                         # กล่องก้อน (text เป็นข้อความปกติแล้ว)
    existing: List[Dict]                      # ข้อสอบทุกข้อของเอกสาร (ทั้งสองชนิด ทั้งสองโหมด)
    save_topics: Callable[[int, Dict], None]  # เก็บหัวข้อคำใบ้ลงกล่องก้อน (no, topics)
    step: Callable[[str], None]               # บอกขั้นที่กำลังทำ
    deadline: float                           # time.monotonic() ที่เลิกเริ่มเรียก AI รอบใหม่


@dataclass
class GenOutput:
    """ผลของตัวออกข้อสอบ · items = ข้อที่ผ่านแล้ว (ยังไม่สลับ) พร้อม sourceChunk / sourcePages / base"""
    items: List[Dict] = field(default_factory=list)
    ai_calls: int = 0
    ai_errors: int = 0
    spares: List[Dict] = field(default_factory=list)   # ข้อที่ผ่านแต่เกินจำนวน (ไม่เก็บลง DB)
