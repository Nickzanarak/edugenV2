import os
# pyrefly: ignore [missing-import]
from dotenv import load_dotenv

load_dotenv()

class Settings:
    PROJECT_NAME: str = "EduGen API"
    VERSION: str = "4.0.0"
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    FIREBASE_PROJECT_ID: str = os.getenv("FIREBASE_PROJECT_ID", "")
    FRONTEND_ORIGINS: str = os.getenv("FRONTEND_ORIGINS", "")
    GOOGLE_APPLICATION_CREDENTIALS: str = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "./service-account.json")
    ALLOW_DEMO_AUTH: bool = os.getenv("ALLOW_DEMO_AUTH", "false").lower() in ("1", "true", "yes")

    # ชื่อโมเดล AI ที่ใช้ทั้งระบบ (เปลี่ยนที่เดียวมีผลทุกฟีเจอร์)
    # Luna รับ temperature ได้แค่ค่าเริ่มต้น ตัวตัดอยู่ใน shared/ai_service.py
    AI_MODEL: str = os.getenv("AI_MODEL", "gpt-6-luna")
    # เวลารอสูงสุดต่อ 1 คำขอ AI (วินาที)
    AI_TIMEOUT: float = float(os.getenv("AI_TIMEOUT", "90"))
    # เวลารอต่อ 1 ครั้งของงานสรุปแบบใหม่ (งานเบื้องหลัง ไม่โดน Azure ตัดที่ 230 วิ)
    # งานหนึ่งรอ AI ได้ถึง 4 ครั้งติดกัน (Map 2 + Reduce 2) ต้องไม่เกิน 10 นาที → ไม่เกิน 150 วิ
    SUMMARY_AI_TIMEOUT: float = float(os.getenv("SUMMARY_AI_TIMEOUT", "150"))
    # เวลารอต่อ 1 ครั้งของงานออกข้อสอบแบบใหม่ (รอบ ง · ส่งทั้งก้อน คำตอบยาว)
    # งานเลิกเริ่มเรียก AI ใหม่หลัง 7 นาที: ครั้งสุดท้ายรอได้ถึง 150 วิ ยังจบก่อน 10 นาที
    QUIZ_AI_TIMEOUT: float = float(os.getenv("QUIZ_AI_TIMEOUT", "150"))

    # เกณฑ์ "คำถามสองข้อนี้ซ้ำกัน" (ความคล้าย 0–1) ใช้ทั้งข้อสอบและคลัง
    # เดิม 0.78 · เจ้าของเปลี่ยนเป็น 0.80 (2026-12-10) ให้ตรงกับสไลด์และงานอ้างอิง
    NEAR_DUP_THRESHOLD: float = 0.80
    CTX_CHAR_LIMIT: int = 30000
    # จำนวนข้อเก่าสูงสุดที่แนบไปกับ prompt "ห้ามออกซ้ำ" (เดิม 30)
    # แบบใหม่ส่งข้อเก่าทุกข้อของเอกสาร: ไม่เกิน 30 ข้อ + ข้อต้นฉบับของข้อประยุกต์อีกไม่เกิน 30 = 60
    # (เจ้าของตกลง 2026-12-10 · ข้อความ prompt ไม่เปลี่ยน แค่รายการยาวขึ้น)
    EXCLUDE_LIST_LIMIT: int = 60

settings = Settings()

if not settings.OPENAI_API_KEY:
    raise RuntimeError("ไม่มี Key ของ Openai กรุณาตรวจที่ไฟล์ .env")