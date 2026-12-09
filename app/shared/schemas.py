from pydantic import BaseModel

# กล่อง "เนื้อหา" ที่สรุป (/summarize) และหัวข้อข้อสอบ (/quiz/topics) ใช้ร่วมกัน

class ContextIn(BaseModel):
    context: str
