from pydantic import BaseModel
from typing import List, Dict, Optional

from app.jobs.models import JobOut


class SummarizeOut(BaseModel):
    overview: str                       # ภาพรวม = ข้อความ
    key_points: List[str]               # ประเด็นสำคัญ = รายการข้อความ
    sections: List[Dict[str, str]]      # หัวข้อย่อย = รายการกล่อง {title, summary}
    data_points: List[Dict[str, str]]   # ตัวเลขสำคัญ = รายการกล่อง {label, value, unit}


# ---------- สรุปแบบใหม่ (รอบ ค) · GET/POST /documents/{docId}/summary ----------


class SummarySection(BaseModel):
    title: str
    summary: str
    start: Optional[int] = None         # ช่วงหน้า (ข้อความพิมพ์เองเป็นหน้าจำลอง หน้าเว็บไม่โชว์)
    end: Optional[int] = None


class DocSummaryOut(BaseModel):
    job: Optional[JobOut] = None        # None = ยังไม่เคยกดสรุป
    overview: str = ""
    keyPoints: List[str] = []
    sections: List[SummarySection] = []
    dataPoints: List[Dict[str, str]] = []
