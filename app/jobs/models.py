from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class JobOut(BaseModel):
    """สถานะงานที่ส่งให้หน้าเว็บ (ไม่มี jobId) · ข้อสอบมีช่องเพิ่ม requested / added (รอบ ง)"""
    model_config = ConfigDict(extra="allow")

    status: str                        # running / done / error
    step: Optional[str] = None         # ขั้นที่กำลังทำ (สรุป: map / reduce) · ไม่บังคับ
    startedAt: datetime
    finishedAt: Optional[datetime] = None
    error: Optional[str] = None        # ข้อความให้ผู้ใช้อ่าน
    errorCode: Optional[str] = None    # รหัสสั้นให้หน้าเว็บแปลง เช่น ai_failed, job_timeout
