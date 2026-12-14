import datetime
from pydantic import BaseModel
from typing import Optional

# ---------------------------------------------------------------- โน้ตแบบใหม่ (รอบ ฉ)

class DocNoteIn(BaseModel):
    """PUT /documents/{docId}/note · ช่องไม่มี = bad_request (ตรวจใน service ให้ได้รูป {code, message})"""
    content: Optional[str] = None


class DocNoteOut(BaseModel):
    content: str
    updatedAt: Optional[datetime.datetime] = None   # None = ยังไม่เคยบันทึก
