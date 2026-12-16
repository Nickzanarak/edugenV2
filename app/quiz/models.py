from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List, Optional

from pydantic import BaseModel

from app.jobs.models import JobOut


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
    kind: Optional[str] = None         # "full" ทำทั้งชุด / "add" ส่งเฉพาะข้อที่ขอเพิ่ม · การส่งเก่า = None
    added: Optional[int] = None        # จำนวนข้อที่ส่งในรอบนั้น
    answers: Dict[str, Optional[str]] = {}


class AnalysisRangeOut(BaseModel):
    """1 ช่วง (= ก้อน) ในผลวิเคราะห์จุดอ่อน (05-plan07 ข้อ 4)"""
    chunk: int
    label: str                         # "หน้า 12-18" / "ส่วนที่ 3"
    topics: List[str] = []             # หัวข้อคำใบ้ 3 ตัวแรก
    moreTopics: bool = False
    total: int
    wrong: int
    status: str                        # weak / good


class AnalysisOut(BaseModel):
    round: int                         # no ของการส่งที่ใช้คิด
    ranges: List[AnalysisRangeOut] = []  # เรียงแล้ว: พลาด (ผิดมากก่อน) → ทำได้ดี
    weakCount: int = 0


class FullRoundOut(BaseModel):
    """รอบ "ทำทั้งชุด" บนปกแฟ้ม (quizStats.lastFull / prevFull)"""
    no: int
    score: int
    total: int


class DocQuizOut(BaseModel):
    """GET /documents/{docId}/quiz · job มี requested / added / type / mode / difficulty / choices"""
    job: Optional[JobOut] = None
    questions: List[DocQuizQuestionOut] = []
    submits: List[DocQuizSubmitOut] = []
    analysis: Optional[AnalysisOut] = None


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
