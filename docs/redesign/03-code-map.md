# แผนที่โค้ด (หลังบ้าน)

> เขียนรอบ ก1 (2026-12-09) · ส่วนหน้าเว็บ แชท 4 เติมท้ายไฟล์
> ใช้ตอนสอบ: กรรมการถามบทไหน เปิดโฟลเดอร์ชื่อนั้น

## หลักการ

- โครงแบบ **แบ่งตามฟีเจอร์ (Package by Feature)**: 1 เรื่อง = 1 โฟลเดอร์ ของที่เรื่องนั้นใช้อยู่ด้วยกันหมด
- ข้างในทุกโฟลเดอร์ใช้ชื่อไฟล์แบบเดียวกัน:
  - `routes.py` = **ประตู** รับคำขอจากหน้าเว็บ แล้วส่งต่อ
  - `*_service.py` = **ตัวทำงานจริง** (ชื่อเดิม เช่น `quiz_service.py`)
  - `models.py` = **หน้าตาข้อมูล** ที่รับเข้าและส่งออก
- แบบเดิม (ก่อน 2026-12-09) แบ่งตามชนิดไฟล์ (Package by Layer): ประตูทุกเรื่องรวมใน `api/routes/` งานจริงรวมใน `services/` เรื่องเดียวจึงกระจาย 3–5 โฟลเดอร์

## โฟลเดอร์ = เรื่อง = หัวข้อ

เล่มใหม่ทุกเรื่องอยู่บทที่ 3 (วิธีการดำเนินงาน) · เลขหัวข้อย่อยเติมตอนเขียนเล่ม · คอลัมน์ lean.md คือเลขหัวข้อในไฟล์สรุประบบเดิม

| โฟลเดอร์ `app/` | เรื่อง | ไฟล์ข้างใน | lean.md | URL ตอนนี้ |
|---|---|---|---|---|
| `reading/` | 1 อ่าน PDF (ข้อความ + รูปผ่าน vision) | `routes.py` (ประตูเก่า) · `pdf_reader.py` (ตัวอ่านจริง รอบ ข) | 4.2 | `/pdf/extract` (เก่า) |
| `chunking/` | 2 แบ่งก้อนตามเรื่อง | `chunking.py` (ตัวเก่า สรุป/ข้อสอบ/ถาม-ตอบเดิมยังใช้) · `topic_chunker.py` (ตัวใหม่ ≤15 ก้อน รอบ ข) | 4.3 | (ไม่มี ใช้ภายใน) |
| `summary/` | 3 สรุป (Map-Reduce) | `routes.py` (ประตูเก่า + ใหม่) · `models.py` · `summarize_service.py` (ตัวเก่า `/summarize`) · `doc_prompts.py` (prompt + สูตรงบ รอบ ค) · `doc_summary.py` (ตัวสรุปใหม่ อ่านกล่องก้อน รอบ ค) | 4.4 | `/summarize` (เก่า) · `/documents/{docId}/summary` |
| `quiz/` | 4 ข้อสอบ (ปกติ + ประยุกต์) | `routes.py` (ประตูเก่า + ใหม่) · `models.py` · `quiz_service.py` (ตัวเก่า เหลือโหมดปกติ + ตัวสร้าง prompt ที่ตัวใหม่ใช้ร่วม) · `doc_quiz.py` (ข้อสอบแบบใหม่: ช่อง `slots/quiz` งาน ตอบ ส่ง ทำใหม่ รอบ ง) · `generator.py` (ตัวออกข้อโหมดปกติใหม่ รอบ ง) · `applied.py` (ตัวออกข้อโหมดประยุกต์ใหม่: ออกข้อปกติแล้วแปลง รอบ ง) · `shuffle.py` (สลับตัวเลือกที่หลังบ้าน รอบ ง) · `nlp.py` (กันข้อซ้ำ) · `safe_math.py` (เช็กเลข) · `prompts/` (`source.py` โหมดปกติ · `convert.py` แปลงเป็นข้อประยุกต์ · `__init__.py` ชื่อโหมด + บรรทัดระดับความยาก) | 4.5, 5 | `/quiz/topics` `/quiz/mcq` `/quiz/tf` (เก่า) · `/documents/{docId}/quiz…` |
| `qa/` | 5 ถาม-ตอบ | `routes.py` (ประตูเก่า + ใหม่) · `models.py` · `qa_service.py` (ตัวเก่า `/qa` ไม่เปลี่ยน) · `doc_qa.py` (ถาม-ตอบแบบใหม่ที่จำบริบท: เลือกรายเรื่อง เช็กว่าตอบครบ + เก็บตก บันทึก `qa` รอบ จ) · `doc_prompts.py` (prompt ถาม-ตอบ 5 ตัว ทางเก่าและใหม่ใช้ร่วม รอบ จ) | 4.6 | `/qa` (เก่า) · `/documents/{docId}/qa` |
| `bank/` | 6 คลังข้อสอบ + ส่งออก PDF | `routes.py` (ประตูเก่า + `sets_router` ใหม่) · `models.py` · `bank_service.py` (คลังเก่า แฟ้มเดียวทั้งรายการ) · `sets_service.py` (คลังแบบใหม่ `bankSets` ชุดละแฟ้ม ข้อละแฟ้ม รอบ ฉ) · `export.py` (สร้าง PDF ใช้ร่วม เก่า + ใหม่) | 6 | `/bank/questions` `/bank/quizzes` `/export/quizzes` (เก่า) · `/bank/sets…` `/export/sets/{setId}` |
| `history/` | 7 ประวัติ + โน้ต | `routes.py` (ประตูเก่า + `doc_router` โน้ตใหม่) · `models.py` · `history_service.py` (ประวัติเก่า) · `notes.py` (โน้ตเก่า) · `doc_note.py` (โน้ตแบบใหม่ใต้เอกสาร `slots/note` รอบ ฉ) | 7 | `/history/...` `/notes/...` (เก่า) · `/documents/{docId}/note` |
| `documents/` | 1–2 สร้างเอกสาร (อ่าน → แบ่งก้อนครั้งเดียว → บันทึก) + ปกแฟ้ม · รายการ เปลี่ยนชื่อ ลบ (แทนแถบประวัติ รอบ ฉ) | `routes.py` · `models.py` · `document_service.py` | (ใหม่) | `/documents` (POST สร้าง · GET รายการ) · `/documents/{docId}` (GET · PATCH · DELETE) |
| `jobs/` | สถานะงานเบื้องหลัง (จองงาน กันกดซ้ำ ค้างเกิน 10 นาที = พัง) ใช้ร่วมสรุป + ข้อสอบ | `job_service.py` · `models.py` (`JobOut`) | (ใหม่) | (ไม่มี ใช้ภายใน) |
| `db/` | 8 ฐานข้อมูล (Firestore) | `firebase.py` · `documents.py` (ปกแฟ้ม + ท่อน + กล่องก้อน รอบ ข · เก็บผล Map ลงกล่อง รอบ ค · เก็บหัวข้อคำใบ้ลงกล่อง รอบ ง · รายการปกทีละหน้า + ลบทั้งกิ่ง รอบ ฉ) | 7 | — |
| `shared/` | ของใช้ร่วม | `config.py` (ตั้งค่า .env) · `security.py` (ล็อกอิน) · `ai_service.py` (ตัวเรียก AI · `create_once` ของงานเบื้องหลัง) · `text.py` (ทำความสะอาดข้อความ) · `timing.py` (จับเวลา) · `health.py` (`/health`) · `schemas.py` (กล่อง "เนื้อหา" ที่สรุปกับข้อสอบใช้ร่วม) | 8 | `/health` |

นอกโฟลเดอร์เรื่อง:
- `app/main.py` จุดเปิดแอป ต่อประตูทุกเรื่องเข้าด้วยกัน **มีรายการ URL ครบทุกเส้น** (ห้ามย้าย: Azure เปิดด้วย `app.main:app`)
- `tests/` เทสต์อัตโนมัติ (`pytest`) · `tests/fake_firestore.py` Firestore ปลอมของชั้น DB ใหม่ · `tests/conftest.py` ตัดตัวต่อ Firestore จริงทุกเทสต์ (รอบ ฉ) · `tools/firestore_cleanup.py` สคริปต์ล้างข้อมูล (ข้อมูลระบบเดิม / บัญชีทดสอบ `test-*` · ค่าเริ่มต้นนับอย่างเดียว · รอบ ฉ) · `tools/check_prompt.py` เช็กว่า prompt โหมดปกติไม่เปลี่ยน (prompt ประยุกต์ใหม่ตรึงด้วย `tests/test_applied_prompts.py` · prompt ถาม-ตอบตรึงด้วย `tests/test_qa_doc_prompts.py` + `tests/test_qa_old_prompts.py`) · `fonts/` ฟอนต์ไทยของ PDF ที่ส่งออก

ยืมข้ามเรื่อง (ตั้งใจ): `bank/` ใช้ `quiz/nlp.py` กันข้อซ้ำในคลัง · `qa/` `quiz/` `summary/` ใช้ `chunking/` · `documents/` ใช้ `reading/pdf_reader.py` + `chunking/topic_chunker.py` + `db/documents.py` · `summary/doc_summary.py` ใช้ `jobs/` + `db/documents.py` + `chunking/topic_chunker.py` (นับขนาดเรื่อง) + ตัวกรองตัวเลขใน `summary/summarize_service.py` · `quiz/doc_quiz.py` ใช้ `jobs/` + `db/documents.py` · `quiz/generator.py` ใช้ตัวสร้าง prompt ใน `quiz/quiz_service.py` · `quiz/applied.py` ใช้ `generator.py` + `chunking/topic_chunker.py` (แบ่งหน้า) · `qa/doc_qa.py` ใช้ `db/documents.py` + `chunking/topic_chunker.py` (แบ่งหน้า) + `chunking/chunking.py` (สารบัญ `build_chunk_index` ตัวเดิม) + `jobs/job_service.py` (แค่ตัวช่วย transaction ไม่ได้เป็นงานเบื้องหลัง) + ตัวแยกบรรทัดหน้าอ้างอิงใน `qa/qa_service.py` · `qa/qa_service.py` (ทางเก่า) เรียก prompt จาก `qa/doc_prompts.py` (ข้อความเดิมทุกไบต์) · `bank/sets_service.py` ใช้ `db/documents.py` (อ่านข้อจาก `slots/quiz` · เช็กเอกสารที่มาถูกลบไหม) + `quiz/nlp.py` (กันข้อซ้ำ) + `jobs/job_service.py` (ตัวช่วย transaction) · `history/doc_note.py` และ `documents/document_service.py` ใช้ `jobs/job_service.py` (ตัวช่วย transaction)

## ที่เก่า → ที่ใหม่ (ไว้แก้ lean.md / สไลด์ที่อ้างที่อยู่เก่า)

| เดิม | ใหม่ |
|---|---|
| `app/api/routes/pdf.py` | `app/reading/routes.py` |
| `app/utils/chunking.py` | `app/chunking/chunking.py` |
| `app/api/routes/summary.py` · `app/services/summarize_service.py` | `app/summary/routes.py` · `app/summary/summarize_service.py` |
| `app/api/routes/quiz.py` · `app/services/quiz_service.py` | `app/quiz/routes.py` · `app/quiz/quiz_service.py` |
| `app/services/prompts/` | `app/quiz/prompts/` |
| `app/utils/nlp.py` · `app/utils/safe_math.py` | `app/quiz/nlp.py` · `app/quiz/safe_math.py` |
| `app/api/routes/qa.py` · `app/services/qa_service.py` | `app/qa/routes.py` · `app/qa/qa_service.py` |
| `app/api/routes/bank.py` · `export.py` · `app/services/bank_service.py` · `app/models/bank.py` | `app/bank/routes.py` · `export.py` · `bank_service.py` · `models.py` |
| `app/api/routes/history.py` · `notes.py` · `app/services/history_service.py` · `app/models/history.py` | `app/history/routes.py` · `notes.py` · `history_service.py` · `models.py` |
| `app/models/schemas.py` | แยกเป็น `quiz/models.py` · `summary/models.py` · `qa/models.py` · `shared/schemas.py` |
| `app/core/config.py` · `security.py` | `app/shared/config.py` · `security.py` |
| `app/services/ai_service.py` · `app/utils/text.py` · `timing.py` · `app/api/routes/health.py` | `app/shared/` ชื่อเดิม |
| `app/db/firebase.py` | ที่เดิม |

## ที่เว้นไว้ให้ของใหม่ (รอบถัดไป)

| รอบ | จะเพิ่ม |
|---|---|
| ข (เสร็จ 2026-12-09) | `reading/pdf_reader.py` · `chunking/topic_chunker.py` · `db/documents.py` · โฟลเดอร์ใหม่ `documents/` (อัปโหลดอยู่ที่นี่ ไม่ใช่ `reading/`) |
| ค (เสร็จ 2026-12-10) | โฟลเดอร์ใหม่ `jobs/` · `summary/doc_prompts.py` · `summary/doc_summary.py` (ทางใหม่อยู่ใน `summary/` แต่ URL ขึ้นต้น `/documents`) |
| ง (เสร็จ 2026-12-10) | `quiz/doc_quiz.py` · `quiz/generator.py` · `quiz/shuffle.py` · `quiz/applied.py` · `quiz/prompts/convert.py` (ทางใหม่อยู่ใน `quiz/` แต่ URL ขึ้นต้น `/documents`) · ลบ `prompts/applied_*.py` 4 ไฟล์ + `tools/check_prompt_applied.py` · `quiz_service.py` เหลือโหมดปกติ (1,476 → 451 บรรทัด) |
| จ (เสร็จ 2026-12-11) | `qa/doc_qa.py` · `qa/doc_prompts.py` (ทางใหม่อยู่ใน `qa/` แต่ URL ขึ้นต้น `/documents`) · prompt ของ `qa_service.py` เดิมย้ายไปเป็นฟังก์ชันใน `doc_prompts.py` (ข้อความเดิม) · `documents/document_service.py` ส่ง `qaCount` |
| ฉ (เสร็จ 2026-12-11) | `documents/`: รายการเอกสาร เปลี่ยนชื่อ ลบ (ในไฟล์เดิม) · `history/doc_note.py` (โน้ตผูกเอกสาร) · `bank/sets_service.py` (คลังแบบใหม่) · `export.py` แยกตัวช่วย `_pdf_response` (ผลเดิม) + เส้น `/export/sets/{setId}` · `shared/config.py` ปิดโหมด demo บน Azure · `tools/firestore_cleanup.py` · `tests/conftest.py` |

อัปเดตตารางนี้ทุกครั้งที่โครงไฟล์เปลี่ยน

## หน้าเว็บ (`frontend/`)

> เขียนรอบ 4ก (2026-12-11) · อัปเดตรอบ 4ข (2026-12-14: ทุกหน้าทำครบ) · รายละเอียดแต่ละรอบอยู่ใน `04-frontend-notes.md`
> หน้าเว็บใหม่เรียกเฉพาะทางใหม่ของหลังบ้าน (`/documents…` `/bank/sets…` `/export/sets…`) · หน้าเดิมย้ายไป `/old` (ลบในรอบ 4ค)

### หลักการ (แบบเดียวกับหลังบ้าน)

- โค้ดอยู่ใน `frontend/src/` · ชื่อย่อ `@/` = `src/`
- `src/app/` = **ที่อยู่หน้า** ของ Next (โฟลเดอร์ = URL) · ไฟล์บาง ๆ แค่เรียกหน้าจอจาก `features/` และครอบ `RequireAuth`
- `src/features/<เรื่อง>/` = **หน้าจอ + คำขอ API ของเรื่องนั้น** · ชื่อโฟลเดอร์ตามหลังบ้าน (`documents` `summary` `quiz` `qa` `bank` `history`) + `account` (เข้าสู่ระบบ ไม่มีโฟลเดอร์หลังบ้าน)
  - `api.ts` = ชนิดข้อมูล + คำขอ + react-query hooks ของเรื่องนั้น
  - `*Screen.tsx` = หน้าจอทั้งหน้า · หน้าตาเขียนด้วยคลาส Tailwind ในไฟล์นั้นเลย (ไม่มีไฟล์ CSS ต่อหน้า · เปลี่ยนเป็น Tailwind 2026-12-12)
- `src/shared/` = **ของใช้ร่วม**: สี/ฟอนต์ (`styles/`) · ชิ้น UI (`ui/`) · ตัวเรียก API + แปลง error (`api/`) · ล็อกอิน (`auth/`) · แถบบน (`layout/`) · วันที่ไทย (`format.ts`)
- `src/app/(new)/` กับ `src/app/(old)/` = "กลุ่มที่อยู่หน้า" (ชื่อในวงเล็บไม่อยู่ใน URL) แต่ละกลุ่มมีโครงหลักของตัวเอง สีหน้าเดิมกับหน้าใหม่ไม่ปนกัน

### URL = หน้าจอ = ไฟล์

| URL | หน้า (02) | ไฟล์หน้าจอ | หลังบ้านที่เรียก | รอบ |
|---|---|---|---|---|
| `/` | หน้าแรก + รออัปโหลด (§5.2–5.3) | `features/documents/HomeScreen.tsx` + `UploadWait.tsx` | `POST /documents` · `GET /documents` | 4ก ✓ |
| `/login` | เข้าสู่ระบบ / สมัคร (§5.11) | `features/account/LoginScreen.tsx` | Firebase Auth อย่างเดียว | 4ก ✓ |
| `/docs` | เอกสารของฉัน (§5.4) | `features/documents/DocsScreen.tsx` + `DeleteDocDialog.tsx` | `GET /documents?cursor=` · `PATCH` / `DELETE /documents/{docId}` | 4ก ✓ |
| `/docs/[docId]/…` | หัวเอกสาร + แท็บ (§5.5) | `features/documents/DocShell.tsx` (ผ่าน `docs/[docId]/layout.tsx`) | `GET /documents/{docId}` | 4ก ✓ |
| `/docs/[docId]/summary` | สรุป (§5.6) | `features/summary/SummaryScreen.tsx` | `GET` `POST /documents/{docId}/summary` | 4ข ✓ |
| `/docs/[docId]/quiz` | ข้อสอบ (§5.7) | `features/quiz/QuizScreen.tsx` (+ `QuizSetup` `QuizPlay` `QuizReview` `parts`) + `features/bank/SaveToSetDialog.tsx` | `/documents/{docId}/quiz…` · `/bank/sets` (เก็บลงชุด) | 4ข ✓ |
| `/docs/[docId]/qa` | ถาม-ตอบ (§5.8) | `features/qa/QaScreen.tsx` + `AnswerText.tsx` (markdown) | `GET` `POST /documents/{docId}/qa` | 4ข ✓ |
| `/docs/[docId]/note` | โน้ต (§5.9) | `features/history/NoteScreen.tsx` | `GET` `PUT /documents/{docId}/note` | 4ข ✓ |
| `/bank` | คลังข้อสอบ (§5.10) | `features/bank/BankScreen.tsx` + `ExportDialog.tsx` | `/bank/sets…` · `/export/sets/{setId}` | 4ข ✓ |
| `/bank/[setId]` | ชุดข้อสอบ (§5.10) | `features/bank/SetScreen.tsx` + `QuestionForm.tsx` + `ExportDialog.tsx` | `/bank/sets/{setId}/questions…` · `/export/sets/{setId}` | 4ข ✓ |
| `/old` | หน้าเว็บเดิม | `app/(old)/old/page.tsx` + `src/components` `hooks` `services` ฯลฯ | ทางเดิม | ลบใน 4ค |

### ของใช้ร่วม (`src/shared/`)

| ไฟล์ | ทำอะไร |
|---|---|
| `styles/globals.css` | ตั้งค่า Tailwind: สี (02 §4.2) ฟอนต์ ขนาดตัวอักษร ระยะ 4px มุมโค้ง เงาก้อน จุดเปลี่ยนจอ การเคลื่อนไหว (ค่าจาก `mockups/v2/style.css`) · ล้างค่าเริ่มของ Tailwind ทิ้ง · กติกาเขียนอยู่ใน 04-frontend-notes.md หัวข้อ "แก้เพิ่ม 2026-12-12" |
| `styles/fonts.ts` | Mitr (หัวข้อ/ปุ่ม) + IBM Plex Sans Thai Looped (ตัวพื้น) ผ่าน `next/font/google` |
| `ui/Icon.tsx` | ไอคอนวาดเอง (SVG path) ไม่ใช้อีโมจิ |
| `ui/Button.tsx` · `Chip.tsx` · `Mark.tsx` · `Skeleton.tsx` | ปุ่ม · ป้าย · ขีดปากกาเน้นคำ · แถบเทาตอนโหลด |
| `ui/StatusBox.tsx` | กล่องว่าง / กล่องพัง / กล่องกำลังทำ + รายการขั้น + นับวินาที + ไอคอนใหญ่ (`BigIcon`) ป้ายหัวกล่อง (`Tag`) แถบวิ่ง (`RunBar`) |
| `ui/Notice.tsx` | ข้อความแจ้งสั้น: error ใต้ช่อง (`FieldError`) · กล่องแดงเล็ก (`ErrorBox`) · กล่องเทา (`NoteBox`) · บรรทัดเตือน (`WarnLine`) |
| `ui/Dialog.tsx` · `MoreMenu.tsx` · `Toast.tsx` | ป๊อปอัป (+ `DialogActions` แถวปุ่มท้าย) · เมนู ••• · ข้อความลอยหลังทำสำเร็จ |
| `api/client.ts` | ตัวเรียก API กลาง แนบบัตรผ่าน แปลง error เป็น `ApiError(code)` · อ่านชื่อไฟล์ไทย (`filename*`) · `apiFile` = ขอไฟล์ (ส่งออก PDF) |
| `api/errors.ts` | รหัส error → ข้อความไทย (`errorText`) |
| `api/job.ts` | งานเบื้องหลัง (สรุป · ออกข้อสอบ): `useJobQuery` ถามซ้ำทุก 2.5 วิตอน running · `useStartJob` (4ข) |
| `auth/firebase.ts` · `session.ts` | เปิด Firebase Auth · บัตรผ่านที่แนบทุกคำขอ (Bearer หรือ `X-User-Id` โหมดทดลอง) |
| `auth/AuthProvider.tsx` · `RequireAuth.tsx` | สถานะล็อกอิน + ป๊อปอัป "เข้าสู่ระบบก่อนนะ" + ต่ออายุบัตร · กันหน้าที่ต้องเข้าสู่ระบบ |
| `layout/TopBar.tsx` | แถบบนทุกหน้า |
| `Providers.tsx` | react-query + ข้อความลอย + ล็อกอิน ครอบทั้งเว็บ |
| `format.ts` | วันที่ไทย (พ.ศ.) |

### ที่เว้นไว้ให้ของใหม่

| รอบ | จะเพิ่ม |
|---|---|
| 4ก (เสร็จ 2026-12-11) | โครง `src/` ทั้งหมด · `shared/` ครบชุด · `features/account/` · `features/documents/` · ย้ายหน้าเดิมไป `app/(old)/` |
| 4ข (เสร็จ 2026-12-14) | `features/summary/` · `features/history/` (โน้ต) · `features/quiz/` · `features/qa/` · `features/bank/` · `shared/api/job.ts` · `react-markdown` · ลบ `features/documents/TabPlaceholder.tsx` แล้ว |
| 4ค | ลบ `app/(old)/` + `src/{components,hooks,services,lib,schemas,types,utils,constants}/` + บรรทัด ignore ใน `eslint.config.mjs` |
