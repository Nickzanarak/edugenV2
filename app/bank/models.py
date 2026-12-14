import datetime
from pydantic import BaseModel
from typing import List, Optional

class ExportOpts(BaseModel):
    showAnswers: bool = False


# ---------------------------------------------------------------- คลังแบบใหม่ (รอบ ฉ)

class BankSetOut(BaseModel):
    setId: str
    title: str
    questionCount: int
    docCount: int = 0            # "จาก N เอกสาร"
    manualCount: int = 0         # "เพิ่มเอง M ข้อ"
    createdAt: Optional[datetime.datetime] = None
    updatedAt: Optional[datetime.datetime] = None
    hasQuestion: Optional[bool] = None   # มีเฉพาะเมื่อส่ง ?docId=&qid= มา


class BankSetListOut(BaseModel):
    items: List[BankSetOut]


class BankSourceOut(BaseModel):
    docId: Optional[str] = None
    fileName: Optional[str] = None


class BankQuestionOut(BaseModel):
    qId: str
    type: str
    question: str
    choices: Optional[List[str]] = None
    answer: str
    explain: str = ""
    order: int
    mode: Optional[str] = None           # source / applied · เพิ่มเอง = None
    source: Optional[BankSourceOut] = None   # None = เพิ่มเอง
    sourceDeleted: bool = False          # เอกสารที่มาถูกลบแล้ว (ยังโชว์ชื่อได้)
    createdAt: Optional[datetime.datetime] = None
    updatedAt: Optional[datetime.datetime] = None


class BankSetQuestionsOut(BaseModel):
    set: BankSetOut
    items: List[BankQuestionOut]
