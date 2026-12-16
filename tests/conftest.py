import os

os.environ.setdefault("OPENAI_API_KEY", "test-key-for-pytest")

import pytest


@pytest.fixture(autouse=True)
def _no_real_firestore(monkeypatch):
    """pytest ห้ามแตะ Firestore จริง (01 §9 ข้อ 22)

    import app.main ต่อ Firestore จริงไว้ (init_firebase) · ชั้นเอกสารเทสต์แทนด้วย Firestore ปลอมอยู่แล้ว
    แต่ log_user_event (บันทึกการสรุป) เคยเรียก firebase.get_firestore_db ตรง → เขียน log จริงลง
    users/test-user/summaries ทุกครั้งที่รันเทสต์สรุป (เจอรอบ ฉ 2026-12-11: เพิ่ม 48 แฟ้มในวันเดียว)
    · log_user_event ลบแล้ว 2026-12-17 แต่คงตัวกันนี้ไว้ เผื่อโค้ดอื่นเรียกตัวต่อเดิม
    ตัดตัวต่อจริงทิ้งทุกเทสต์ · เทสต์ที่ต้องใช้ DB ปลอมก็ monkeypatch ของตัวเองทับได้ตามเดิม
    """
    from app.db import firebase
    monkeypatch.setattr(firebase, "_db", None)
    monkeypatch.setattr(firebase, "get_firestore_db", lambda: None)
