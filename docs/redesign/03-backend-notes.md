# บันทึกการสร้างหลังบ้าน (แชท 3)

> แต่ละรอบเขียนต่อท้าย: เปลี่ยนอะไร · API · สิ่งที่แชท 4 ต้องรู้
> ผังไฟล์ดู `03-code-map.md`

## รอบ ก1 — จัดโครงไฟล์ (2026-12-09)

**ทำอะไร:** ย้ายไฟล์หลังบ้านจากแบบแบ่งตามชนิดไฟล์ (`api/routes`, `services`, `utils`, `models`, `core`) เป็นแบบ 1 เรื่อง = 1 โฟลเดอร์ (`reading`, `chunking`, `summary`, `quiz`, `qa`, `bank`, `history`, `db`, `shared`) · **ย้ายอย่างเดียว ไม่เปลี่ยนการทำงาน**

ที่แก้นอกจากย้าย:
- import ทุกไฟล์ในโค้ด เทสต์ และ `tools/` ให้ชี้ที่ใหม่ (รวมชื่อโมดูลใน `monkeypatch` ของเทสต์)
- `app/main.py` แก้แค่บรรทัด import (เรียกชื่อเดิม `pdf`, `quiz` ฯลฯ ผ่าน `as`) บรรทัด `include_router` และ prefix เหมือนเดิม
- `app/models/schemas.py` แยกตามเรื่อง: `quiz/models.py` (ExcludeItem, QuizIn, TopicsOut) · `summary/models.py` (SummarizeOut) · `qa/models.py` (QAIn) · `shared/schemas.py` (ContextIn ที่สรุปกับข้อสอบใช้ร่วม) · ตัวคลาสก๊อปมาทุกตัวอักษร
- `bank/export.py`: ทางหาโฟลเดอร์ `fonts/` ย้อนขึ้น 3 ชั้นแทน 4 (ไฟล์อยู่ลึกน้อยลง 1 ชั้น) ไม่แก้ = PDF ที่ส่งออกไม่มีฟอนต์ไทย
- ลบโฟลเดอร์ว่างที่เหลือ (`api/`, `services/`, `utils/`, `models/`, `core/` รวม `__init__.py` ที่มีแค่คอมเมนต์)

ไม่แตะ: `frontend/` · `lean.md` (ที่อ้างที่อยู่เก่า ดูตารางเทียบใน `03-code-map.md`) · deploy (`app/`, `fonts/`, `requirements*.txt` ที่เดิม · Azure เปิด `app.main:app` เหมือนเดิม)

**เช็กแล้ว:**
- `pytest` 277 ผ่าน (เท่าก่อนย้าย)
- `tools/check_prompt.py` 6/6 ตรงทุกตัวอักษร · `tools/check_prompt_applied.py` ตรงทุกกรณี
- OpenAPI (URL 18 เส้น 23 คำสั่ง + หน้าตาข้อมูลรับ-ส่งทุกตัว) ของโค้ดเก่า (HEAD 30342b0) กับโค้ดใหม่ **เหมือนกันทุกไบต์**
- ส่งออก PDF ทดลองในเครื่อง: โหลดฟอนต์ THSarabunNew ได้

**API:** ไม่เปลี่ยน หน้าเว็บไม่ต้องแก้

**เก็บกวาด (เจ้าของ OK 2026-12-09):**
- `data/` (โน้ตกับคลังเก่าในเครื่อง 66 ไฟล์ ไม่ขึ้น git โค้ดไม่ได้ใช้แล้ว) ย้ายไปไว้ `Desktop\EduGen-old-data` ไม่ได้ลบ
- ลบ `docs/azure/azure_readiness_audit.md` (ล้าสมัย ดูของเก่าได้จาก git) · `docs/azure/app-service.md` เก็บไว้

**ยกไปรอบหลัง:**
- `reading/routes.py` ยังมีโค้ดอ่าน PDF อยู่ในไฟล์ประตู → แยกออกในรอบ ข ตอนสร้างอัปโหลดแบบใหม่ (เจ้าของตกลง)
- `quiz/quiz_service.py` ยาว 1,458 บรรทัด (ปกติ + ประยุกต์เก่าปนกัน) → สั้นลงในรอบ ง
