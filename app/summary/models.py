from pydantic import BaseModel
from typing import List, Dict, Optional

from app.jobs.models import JobOut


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
