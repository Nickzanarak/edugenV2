# 05b — แผนลงมือทำ: วิเคราะห์จุดอ่อน · ทบทวน · ความก้าวหน้า

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** เพิ่ม 3 ฟังก์ชันตาม `05-plan07-design.md` ให้ใช้ได้ครบวงจร คือ ส่งข้อสอบ → เห็นช่วงที่พลาด → ทบทวน 4 ข้อ → ทำใหม่ → เห็นกราฟและหน้าความก้าวหน้า

**Architecture:**
- หลังบ้านคิดผลวิเคราะห์ตอนกดส่ง แล้วเก็บไว้ใน `slots/quiz.analysis`
- ข้อทบทวนเก็บในช่องใหม่ `slots/review` ใช้ตัวออกข้อเดิม `generator.generate()` แบบส่งไปกล่องเดียว และใช้ระบบงานเบื้องหลังเดิม `job_service`
- หน้าความก้าวหน้าอ่านแค่ปกแฟ้ม ผ่าน `GET /progress`

**Tech Stack:**
- หลังบ้าน: Python FastAPI + Firestore (เทสต์ใช้ `tests/fake_firestore.py`)
- หน้าเว็บ: Next.js + React Query + Tailwind (`frontend/`)

**Spec:** `docs/redesign/05-plan07-design.md` — คนทำต้องอ่านทั้งสองไฟล์ ถ้าแผนนี้ไม่ได้พูดถึงเรื่องไหน ให้ยึดตาม spec

## Global Constraints

- **ห้ามแก้ข้อความ prompt ใด ๆ**
- **ห้ามเปลี่ยนวิธีคิดคะแนน** ที่ `doc_quiz.py:312-314` (`score/total` ต้องเท่าเดิมทุกกรณี)
- **ห้าม git commit / push / merge** เจ้าของทำเอง · จบแต่ละขั้น (ขั้น 1–6) ให้หยุดรอเจ้าของดูก่อน
- เช็กหลังบ้าน (ทั้งคู่ต้องผ่าน):
  - `.venv/Scripts/python.exe -m pytest` ผ่านทั้งหมด
  - `.venv/Scripts/python.exe tools/check_prompt.py` ได้ 6/6
- เช็กหน้าเว็บ (โปรเจกต์ไม่มีเทสต์หน้าเว็บ): `npm --prefix frontend run lint` และ `npm --prefix frontend run build` ต้องผ่านทั้งคู่
- ค่าตายตัวของข้อทบทวน:
  - โหมด `source` · ระดับ `medium` · ปรนัย 4 ตัวเลือก
  - ปรนัย 2 ข้อ + ถูก/ผิด 2 ข้อ
  - กดได้ครั้งเดียวต่อช่วง ตลอดอายุเล่ม · ไม่นับในเพดาน 30 ข้อ
- ข้อความบนจอเป็นภาษาไทยง่าย ๆ · สถานะ (พลาด / ทำได้ดี / ถูก / ผิด) ต้องมีไอคอนคู่กับคำเสมอ
- ข้อความที่พิมพ์เอง (`sourceType != "pdf"`) ห้ามโชว์เลขหน้า ให้ใช้ "ส่วนที่ N"
- error ของ API ใช้รูปเดิม `{"detail": {"code", "message"}}`
- ไม่เพิ่มไลบรารีใหม่ทั้งหลังบ้านและหน้าเว็บ
- ทางของหน้าความก้าวหน้าคือ `/progress` (ห้ามใช้ `/documents/progress` เพราะชนกับ `/documents/{docId}`)
- ลองบนเว็บจริงที่ต้องออกข้อสอบ = เรียก AI เสียเงิน → **ขอ OK เจ้าของก่อนทุกครั้ง** และลองแค่ 1 เล่ม 1 รอบ

**จุดที่แผนนี้ทำต่างจาก spec ข้อ 4.4 / 7.3** (เรื่องวิธีทำ ผู้ใช้มองไม่เห็นความต่าง · แก้ใน 05 แล้ว)
1. `reviewPending` เก็บเป็น**ช่องบนสุดของปกแฟ้ม** ไม่อยู่ใน `quizStats`
   - เหตุผล: งานออกข้อสอบหลัก (`_appender` ที่ `doc_quiz.py:199`) เขียน `quizStats` ทับทั้งก้อน และไม่รู้สถานะทบทวน
   - ช่องนี้ไม่ส่งออกทาง API ของเอกสาร มีแค่ `/progress` ที่อ่าน
2. `lastFull` / `prevFull` คิดจาก `submits` ทุกครั้งใน `_stats()` จึงไม่หายเมื่อถูกเขียนทับ
3. ตัด `computedAt` ออกจาก `analysis` เพราะไม่มีใครใช้

## Review Focus

1. **เอกสารที่ส่งข้อสอบก่อนมีฟีเจอร์นี้** (`submits` ไม่มี `kind` · ช่องไม่มี `analysis` · ปกไม่มี `reviewPending`)
   - GET ต้องเติมผลวิเคราะห์ให้เอง
   - กราฟโชว์ "ครั้งที่ N" แบบไม่มีป้าย
   - หน้าความก้าวหน้าใช้ค่าเริ่มต้น และไม่ขึ้น ▲▼
   - เทสต์: Task 2, 10
2. **งานออกข้อสอบหลักจบหลังทบทวนเสร็จ:** `reviewPending` บนปกต้องไม่ถูกเขียนทับ (เทสต์: Task 6)
3. **กดทบทวนซ้ำ**
   - กดช่วงเดียวกันจาก 2 แท็บ → ต้องไม่สร้างรายการซ้ำ
   - กดช่วงที่รอบใหม่กลายเป็น "ทำได้ดี" แล้ว → ต้องตอบ 409
   - เทสต์: Task 5
4. **กล่องก้อนที่ไม่มีหัวข้อคำใบ้** (`topics` เป็น null): ชื่อช่วงต้องไม่พัง และออกข้อทบทวนได้ (เทสต์: Task 1, 5)
5. **กด "ทำข้อสอบใหม่" แล้วทำค้าง** แล้วเปิดผลวิเคราะห์: ผลยังเป็นของการส่งครั้งล่าสุด และกดทบทวนได้ (เทสต์: Task 2)

---

## แผนที่ไฟล์

| ไฟล์ | หน้าที่ | Task |
|---|---|---|
| `app/quiz/analysis.py` (ใหม่) | ฟังก์ชันล้วน: ชื่อช่วง · ผลวิเคราะห์ · นับช่วงรอทบทวน | 1 |
| `app/quiz/doc_quiz.py` | `kind/added` ตอนส่ง · เก็บ `analysis` · `_stats` ใหม่ · เติมย้อนหลัง | 2 |
| `app/quiz/models.py` | `AnalysisOut` · ช่องใหม่ของ submit | 2 |
| `app/db/documents.py` | ค่าเริ่มต้นปก · `read_chunks_light` · `read_chunk` · `stream_covers` | 2, 5, 10 |
| `app/documents/models.py` | `QuizStatsOut` ช่องใหม่ | 2 |
| `app/review/` (ใหม่: `__init__.py`, `review_service.py`, `routes.py`, `models.py`) | ข้อทบทวนทั้งหมด | 5–7 |
| `app/progress/` (ใหม่: `__init__.py`, `progress_service.py`, `routes.py`, `models.py`) | หน้าความก้าวหน้า | 10 |
| `app/main.py` | ต่อ router ใหม่ 2 ตัว | 7, 10 |
| `frontend/src/features/quiz/api.ts`, `features/documents/api.ts` | type ใหม่ | 3 |
| `frontend/src/features/quiz/AnalysisBox.tsx` (ใหม่) | กล่องผลวิเคราะห์ | 3, 9 |
| `frontend/src/features/quiz/ScoreChart.tsx` (ใหม่) | กราฟแท่ง | 4 |
| `frontend/src/features/quiz/QuizScreen.tsx`, `QuizReview.tsx`, `QuizPlay.tsx` | วางกล่อง / กราฟ / ลิงก์ / สภาพใหม่ | 3, 4, 9 |
| `frontend/src/features/review/` (ใหม่: `api.ts`, `state.ts`, `ReviewScreen.tsx`) | ข้อทบทวนฝั่งหน้าเว็บ | 8, 9 |
| `frontend/src/features/progress/` (ใหม่: `api.ts`, `ProgressScreen.tsx`) + `frontend/src/app/progress/page.tsx` | หน้าความก้าวหน้า | 11 |
| `frontend/src/shared/layout/TopBar.tsx` | ปุ่มเมนูที่ 3 | 11 |
| `tests/test_quiz_analysis.py` (ใหม่), `tests/test_doc_quiz.py`, `tests/test_documents_manage.py`, `tests/test_review.py` (ใหม่), `tests/test_progress.py` (ใหม่) | เทสต์ | |

---

# ขั้น 1 — หลังบ้าน: ผลวิเคราะห์ + ป้ายรอบ

### Task 1: ฟังก์ชันวิเคราะห์ (`app/quiz/analysis.py`)

**Files:**
- Create: `app/quiz/analysis.py`
- Test: `tests/test_quiz_analysis.py`

**Interfaces:**
- Consumes: `generator.page_label(box, cover)` (`app/quiz/generator.py:110`) · คืน `""` เมื่อไม่ใช่ PDF
- Produces:
  - `TOPICS_SHOWN = 3`
  - `range_label(box: Dict, source_type: str) -> str`
    - PDF → `page_label(box, {"sourceType": source_type})` เช่น `"หน้า 12-18"` / `"หน้า 7"`
    - ได้ `""` → `f"ส่วนที่ {box['no']}"`
  - `range_topics(box: Dict) -> Tuple[List[str], bool]`
    - คืน 3 ตัวแรกของ `topics.items` คู่กับ `True` ถ้ามีมากกว่า 3
    - `topics` เป็น None หรือว่าง → `([], False)`
  - `compute(questions: List[Dict], submits: List[Dict], boxes: List[Dict], source_type: str) -> Optional[Dict]`
    - `boxes` = กล่องแบบเบา `{no, start, end, topics}`
    - ไม่มีการส่ง → `None`
    - คืน `{"round": int, "ranges": [...], "weakCount": int}`
    - แต่ละช่วงคือ `{"chunk", "label", "topics", "moreTopics", "total", "wrong", "status": "weak"|"good"}`
  - `review_pending(analysis: Optional[Dict], review_ranges: Dict[str, Dict]) -> int`
    - นับช่วง `weak` ที่ `review_ranges.get(str(chunk), {}).get("status") != "done"`

- [ ] **Step 1: เขียนเทสต์ที่ยังไม่ผ่าน** ใน `tests/test_quiz_analysis.py` (ข้อมูลทำมือ ไม่ใช้ DB)
  - `test_one_wrong_is_weak_all_right_is_good`
    - ช่วง 1 ผิด 1 จาก 3 → `status == "weak"`, `wrong == 1`, `total == 3`
    - ช่วง 2 ถูก 1 จาก 1 → `status == "good"`
  - `test_sort_weak_by_wrong_desc_then_chunk_then_good_by_chunk`
    - ช่วง 3 ผิด 1 · ช่วง 1 ผิด 2 · ช่วง 2 ผิด 1 · ช่วง 4 ดี
    - ลำดับ `chunk` ต้องเป็น `[1, 2, 3, 4]` และ `weakCount == 3`
  - `test_uses_latest_submit_only` — ครั้งที่ 1 ผิด ครั้งที่ 2 ถูกหมด → `round == 2` และทุกช่วง `"good"`
  - `test_questions_added_after_last_submit_are_ignored` — qid ที่ไม่อยู่ใน `answers` ของการส่งล่าสุด ไม่ถูกนับใน `total`
  - `test_applied_question_counts_in_its_own_chunk` — ข้อ `mode="applied"`, `sourceChunk=2`, มี `base` → นับในช่วง 2
  - `test_answer_compare_ignores_case` — `answer="true"` ตอบ `"TRUE"` → ถูก
  - `test_no_submits_returns_none` — `compute(qs, [], boxes, "pdf") is None`
  - `test_label_pdf_text_and_missing_topics`
    - PDF `start=12, end=18` → `"หน้า 12-18"`
    - PDF `start=end=7` → `"หน้า 7"`
    - `source_type="text"` และ `no=3` → `"ส่วนที่ 3"`
    - `topics=None` → `([], False)`
    - มี 5 หัวข้อ → ได้ 3 ตัวแรก + `True`
  - `test_review_pending_counts_weak_not_done`
    - weak 3 ช่วง: `done` 1 · `open` 1 · ไม่มีรายการ 1 → ได้ `2`
    - `review_pending(None, {}) == 0`
- [ ] **Step 2: รันให้เห็นว่าพัง** `.venv/Scripts/python.exe -m pytest tests/test_quiz_analysis.py -v` → FAIL (`ModuleNotFoundError`)
- [ ] **Step 3: เขียน `app/quiz/analysis.py` ตาม Interfaces และ spec ข้อ 4.1–4.3**
  - ใช้ `last = submits[-1]` เทียบคำตอบแบบเดียวกับ `doc_quiz.py:313`
  - ข้ามข้อที่หา qid ไม่เจอ หรือ `sourceChunk` เป็น None
  - ช่วงที่ไม่มีกล่องใน `boxes` ใช้ `{"no": chunk}` แทน (ชื่อจะเป็น "ส่วนที่ N")
- [ ] **Step 4: รันให้ผ่าน** คำสั่งเดิม → PASS ทั้งหมด

### Task 2: เก็บผลวิเคราะห์ + ป้ายรอบ ตอนกดส่ง

**Files:**
- Modify: `app/quiz/doc_quiz.py` (`_stats` `:68` · `public_view` `:119` · `get` `:146` · `submit` `:291`)
- Modify: `app/quiz/models.py` (`DocQuizSubmitOut`, `DocQuizOut`)
- Modify: `app/db/documents.py` (`:155` ค่าเริ่มต้นปก · เพิ่ม `read_chunks_light` ต่อจาก `read_chunks` `:297`)
- Modify: `app/documents/models.py:19` (`QuizStatsOut`)
- Test: `tests/test_doc_quiz.py`, `tests/test_documents_manage.py`

**Interfaces:**
- Consumes: `analysis.compute`, `analysis.review_pending` (Task 1)
- Produces:
  - `documents.read_chunks_light(uid: str, doc_id: str, db=None) -> List[Dict]` · ใช้ `.collection("chunks").select(["no", "start", "end", "topics"]).stream()`
  - `doc_quiz.REVIEW_SLOT = "review"` และ `doc_quiz.review_ref(cover_ref)` → `cover_ref.collection("slots").document("review")` (Task 5 ใช้ต่อ)
  - `doc_quiz.ensure_analysis(uid: str, doc_id: str) -> Optional[Dict]`
    - ถ้ามีการส่ง แต่ `analysis` หายไป หรือ `analysis.round` ไม่ตรง `no` ของการส่งล่าสุด → คำนวณใหม่ เขียน `analysis` ลงช่อง และเขียน `reviewPending` ลงปก ใน transaction เดียว
    - คืน `analysis` ปัจจุบัน
    - Task 5 เรียกก่อนเริ่มงานทบทวน
  - `submits[]` มีช่องเพิ่ม `kind: "full"|"add"` และ `added: int`
  - `public_view` คืน `analysis` และ `submits[].kind/added`
  - `_stats(questions, submits)` คืน 4 ช่องเดิม + `lastFull` / `prevFull`
    - คือ `{no, score, total}` ของการส่งที่ `kind == "full"` ล่าสุด / ก่อนหน้านั้น หรือ `None`
    - การส่งเก่าที่ไม่มี `kind` ไม่นับเป็น full
  - ปกแฟ้มมีช่องบนสุด `reviewPending: int` (ค่าเริ่มต้น 0)
  - ใน `app/quiz/models.py` มี `AnalysisRangeOut`, `AnalysisOut`, `FullRoundOut` (`FullRoundOut` ใช้ซ้ำใน `app/documents/models.py`)

- [ ] **Step 1: แก้เทสต์เดิมให้ตรงของใหม่ แล้วเขียนเทสต์ใหม่**
  - แก้เทสต์เดิม 3 จุด
    - `test_doc_quiz.py:286` → `quizStats` มี 4 ช่องเดิมเท่าเดิม + `lastFull == {"no": 1, "score": 4, "total": 4}` และ `prevFull is None` (รอบ 2 เป็น `add`)
    - `test_doc_quiz.py:331` → `{"job": None, "questions": [], "submits": [], "analysis": None}`
    - `test_documents_manage.py:102` → `quizStats` เริ่มต้นมี `"lastFull": None, "prevFull": None`
  - `test_submit_kind_full_add_full_after_retake`
    - ส่งครั้งแรก → `kind == "full"`, `added == 4`
    - ขอเพิ่ม 2 แล้วส่ง → `"add"`, `added == 2`
    - retake แล้วส่ง → `"full"`, `added == 6`
    - `score/total` ทุกครั้งเท่ากับที่ `submit()` คืน
  - `test_last_full_prev_full_shift` — full → add → full แล้วได้ `prevFull.no == 1` และ `lastFull.no == 3`
  - `test_submit_stores_analysis_and_review_pending`
    - ตอบผิดหมดแล้วส่ง → `get()["analysis"]["weakCount"] >= 1`
    - ปก `reviewPending == weakCount`
    - `ranges[0]["label"]` ขึ้นต้นด้วย `"หน้า "`
  - `test_analysis_survives_retake_midway` — ส่ง แล้ว retake แต่ยังไม่ส่ง → `get()["analysis"]["round"] == 1` (Review Focus 5)
  - `test_get_backfills_old_document` (Review Focus 1)
    - เขียนช่องแบบเก่าตรง ๆ: `submits` ไม่มี `kind` และไม่มี `analysis`
    - `get()` ต้องคืน `analysis` ที่ `round` ตรงการส่งล่าสุด และปกมี `reviewPending`
  - `test_job_append_keeps_review_pending` — ตั้งปก `reviewPending = 2` แล้วรันงานออกข้อเพิ่ม → ยังเป็น 2
- [ ] **Step 2: รันให้เห็นว่าพัง** `.venv/Scripts/python.exe -m pytest tests/test_doc_quiz.py tests/test_documents_manage.py -v` → FAIL
- [ ] **Step 3: เขียนโค้ดตาม Interfaces**
  - `submit()`
    - อ่าน `read_chunks_light` ก่อนเปิด transaction (กล่องก้อนไม่เปลี่ยน)
    - ใน transaction อ่านปก ช่อง quiz และช่อง review ด้วย `tx` **ให้ครบก่อนเขียนอะไรทั้งนั้น** (ตัวปลอมไม่ยอมให้อ่านหลังเขียน)
    - `kind = "full"` ถ้าข้อที่ยังไม่ล็อกมีเท่ากับจำนวนข้อทั้งหมด
    - เขียน `analysis` ลงช่อง และเขียน `reviewPending` ลงปกพร้อมกับ `quizStats`
  - `get()` เรียก `ensure_analysis` ก่อนอ่าน (ปกติแค่เทียบ `round` ไม่เขียนอะไร)
- [ ] **Step 4: รันให้ผ่าน**
  - `.venv/Scripts/python.exe -m pytest` → PASS ทั้งหมด
  - `.venv/Scripts/python.exe tools/check_prompt.py` → 6/6
- [ ] **Step 5: จุดหยุด ขั้น 1** บอกเจ้าของว่าขั้น 1 เสร็จ (เทสต์ผ่าน · บนจอยังไม่มีอะไรเปลี่ยน) แล้วรอเจ้าของ commit เอง

---

# ขั้น 2 — หน้าเว็บ: กล่องผลวิเคราะห์ + กราฟแท่ง

### Task 3: type ใหม่ + กล่องผลวิเคราะห์ + สภาพ "analysis"

**Files:**
- Create: `frontend/src/features/quiz/AnalysisBox.tsx`
- Modify: `frontend/src/features/quiz/api.ts` (`QuizSubmit` `:30`, `DocQuiz` `:48`)
- Modify: `frontend/src/features/documents/api.ts:9` (`QuizStats`)
- Modify: `frontend/src/features/quiz/QuizReview.tsx` (`QuizResult` `:23` รับ `analysis` และวางกล่องหลังกล่องคะแนน `<section>` `:42` ก่อนแถวปุ่ม)
- Modify: `frontend/src/features/quiz/QuizPlay.tsx` (ลิงก์ "ดูผลวิเคราะห์ครั้งล่าสุด")
- Modify: `frontend/src/features/quiz/QuizScreen.tsx` (`type View` `:60` · `patchCover` `:115` · ส่ง `analysis` ที่ `:250`)

**Interfaces:**
- Produces (TypeScript):
  - `QuizSubmit` เพิ่ม `kind?: "full" | "add" | null; added?: number | null`
  - `type AnalysisRange = { chunk: number; label: string; topics: string[]; moreTopics: boolean; total: number; wrong: number; status: "weak" | "good" }`
  - `type Analysis = { round: number; ranges: AnalysisRange[]; weakCount: number }`
  - `DocQuiz` เพิ่ม `analysis: Analysis | null`
  - `type FullRound = { no: number; score: number; total: number }` · `QuizStats` เพิ่ม `lastFull?: FullRound | null; prevFull?: FullRound | null`
  - `AnalysisBox({ analysis, renderAction }: { analysis: Analysis; renderAction?: (r: AnalysisRange) => ReactNode })` (Task 9 ส่ง `renderAction` มาใส่ปุ่ม)
  - `QuizPlay` รับ prop ใหม่ `onShowAnalysis?: () => void` (ไม่ได้ส่งมา = ไม่โชว์ลิงก์)
  - `type View = "auto" | "setup" | "done" | "analysis"`

- [ ] **Step 1:** เพิ่ม type ตาม Interfaces · แก้ `QuizScreen.tsx:115` ให้เป็น `quizStats: { ...have, ...stats }` (ไม่ทำ `lastFull/prevFull` ที่จำไว้หาย)
- [ ] **Step 2: ทำ `AnalysisBox` ตาม spec ข้อ 4.5**
  - หัวกล่อง "ผลวิเคราะห์ (ส่งครั้งที่ {round})"
  - แถวของช่วงที่พลาดเรียงกันดังนี้
    - ไอคอน ✗ + คำ "พลาด"
    - `label` · `topics.join(", ")` (ต่อท้าย `", …"` ถ้า `moreTopics`)
    - "ผิด {wrong} จาก {total}"
    - `renderAction?.(r)`
  - ช่วงที่ทำได้ดี: ยุบไว้ใน `<details>` หัวว่า "ทำได้ดี {n} ช่วง" · ไม่มีช่วงที่พลาดเลย → หัวว่า "ทำได้ดีทุกช่วง"
  - สีและไอคอนใช้ชุดเดียวกับ `VERDICT` ที่ `QuizReview.tsx:96`
- [ ] **Step 3: วางกล่องในหน้าผลสอบ** — ส่ง `data.analysis` เข้า `QuizResult` · ถ้าไม่มี `analysis` ไม่ต้องโชว์กล่อง
- [ ] **Step 4: ทำสภาพ `"analysis"` ใน `QuizScreen`**
  - โชว์ `AnalysisBox` + ปุ่ม "กลับไปทำข้อสอบ" แบบเดียวกับ `QuizDone` (`QuizReview.tsx:80`)
  - ส่ง `onShowAnalysis` ให้ `QuizPlay` เฉพาะเมื่อ `data.analysis` มีค่า
  - ตอนเปิดหน้า: อ่าน `window.location.search` ใน `useEffect` · ถ้า `view=analysis` และยังมีข้อค้าง → `setView("analysis")`
  - **ห้ามใช้ `useSearchParams`** เพราะ `next build` จะบังคับให้ครอบ Suspense
- [ ] **Step 5: เช็ก** lint + build ผ่าน

### Task 4: กราฟแท่ง "ประวัติคะแนน"

**Files:**
- Create: `frontend/src/features/quiz/ScoreChart.tsx`
- Modify: `frontend/src/features/quiz/QuizReview.tsx`
  - ใน `QuizResult` วางกราฟหลังแถวปุ่ม ก่อนหัวข้อ "เฉลยทีละข้อ" (`:69`)
  - ลบ `<History>` ที่ `:74` **ออกจาก `QuizResult` เท่านั้น** (`QuizDone` `:88` ไม่แตะ)

**Interfaces:**
- Consumes: `QuizSubmit` (Task 3) · `History` และ `submitLabel` (`QuizPlay.tsx:146`) ของเดิม
- Produces: `ScoreChart({ submits }: { submits: QuizSubmit[] })`

- [ ] **Step 1:** อ่าน skill `dataviz` ก่อนเขียนกราฟ
- [ ] **Step 2: ทำ `ScoreChart` ตาม spec ข้อ 6.1**
  - หัวข้อ "ประวัติคะแนน" · 1 แท่งต่อการส่ง 1 ครั้ง สูงตาม `score/total`
  - ใต้แท่งมี 3 บรรทัด
    - บรรทัด 1: `ครั้งที่ {no}`
    - บรรทัด 2: `kind === "full"` → `"ทำทั้งชุด"` · `kind === "add"` → `` `+${added} ข้อ` `` · ไม่มีค่า → ว่าง
    - บรรทัด 3: `{score}/{total}`
  - แท่งของรอบทำทั้งชุดกับรอบเพิ่มข้อ ต่างกันด้วยลายหรือความเข้มของสี และมีคำกำกับเสมอ
  - ทำให้เตี้ย (ไม่เกินราว 140px) ใช้ div หรือ SVG · ไม่เพิ่มไลบรารี
  - มี `aria-label` สรุปทุกแท่งไว้ให้โปรแกรมอ่านจอ
  - ถ้า `submits.length < 2` → โชว์ `History` แบบเดิมตรงตำแหน่งนี้แทน
- [ ] **Step 3: เช็ก** lint + build ผ่าน
- [ ] **Step 4: ลองบนเว็บ** (ขอ OK เจ้าของก่อน เพราะต้องออกข้อสอบ 1 ครั้ง)
  - `preview_start backend` + `preview_start frontend`
  - ออกข้อ 5 ข้อ แล้วส่งแบบตอบผิดบางข้อ → ต้องเห็นกล่องผลวิเคราะห์ใต้คะแนน
  - ขอเพิ่ม 2 ข้อ แล้วส่ง → กราฟมี 2 แท่ง ป้าย "ทำทั้งชุด" / "+2 ข้อ" อยู่ก่อนเฉลยทีละข้อ
  - ระหว่างมีข้อค้าง ลิงก์ "ดูผลวิเคราะห์ครั้งล่าสุด" ต้องใช้ได้
  - จับภาพจอให้เจ้าของดู
- [ ] **Step 5: จุดหยุด ขั้น 2** รอเจ้าของดูหน้าจอ แล้ว commit เอง

---

# ขั้น 3 — หลังบ้าน: ข้อทบทวน

### Task 5: งานออกข้อทบทวน

**Files:**
- Modify: `app/db/documents.py` (เพิ่ม `read_chunk` ต่อจาก `read_chunks` `:297`)
- Create: `app/review/__init__.py`, `app/review/review_service.py`
- Test: `tests/test_review.py` (และเทสต์ `read_chunk` วางในไฟล์เดียวกับเทสต์ `read_chunks` เดิม)

**Interfaces:**
- Consumes
  - จาก Task 2: `doc_quiz.review_ref`, `doc_quiz.ensure_analysis`
  - ของเดิม: `doc_quiz._new_qid`, `doc_quiz.DEADLINE_SECONDS`, `generator.generate`, `S.shuffle_batch`
  - ของเดิมใน `job_service`: `claim`, `run`, `view`, `expire_if_stale`, `JobError`
- Produces
  - `documents.read_chunk(uid: str, doc_id: str, no: int, cover: Optional[Dict] = None, db=None) -> Dict`
    - เช็ก `textHash` และคลายบีบอัด แบบเดียวกับ `read_chunks`
    - ไม่มีกล่อง หรือ hash ไม่ตรง → `DocumentCorrupt`
  - ค่าคงที่: `MCQ_COUNT = 2`, `TF_COUNT = 2`, `DIFFICULTY = "medium"`, `CHOICES = 4`
  - `class ReviewError(Exception)` มี `code`, `message`, `status` แบบเดียวกับ `QuizError`
  - `public_view(slot: Dict) -> Dict` → `{"job": js.view(...), "ranges": {...}}`
  - `get(uid, doc_id) -> Dict` (เรียก `expire_if_stale` ก่อนอ่าน)
  - `start(uid, doc_id, body) -> Tuple[Dict, Optional[str], int]`
    - body `{"chunk": int}` ผิดรูป → 400 `bad_request`
    - ไม่พบเอกสาร → 404 `not_found`
    - **ก่อนจองงาน:** เรียก `ensure_analysis` ถ้าช่วงไม่ใช่ `weak` → 409 `review_not_allowed`
    - **ใน `check` ของ `js.claim`** (เห็นแค่ข้อมูลช่อง review): มี `ranges[str(chunk)]` แล้ว → 409 `review_not_allowed`
  - `run(uid, doc_id, job_id, chunk) -> None`
  - `_generate(inp: GenInput) -> GenOutput` เรียก `generator.generate` (เทสต์ monkeypatch ตัวนี้)
  - รายการของช่วงหนึ่ง (spec ข้อ 5.6):
    - `{chunk, label, topics, moreTopics, requested: 4, got, difficulty: "medium", choices: 4, questions, firstTryCorrect: None, status: "open", createdAt, finishedAt: None}`
    - แต่ละข้อใน `questions`: `{qid, type, question, choices, answer, explain, sourceChunk, sourcePages, draft: None, tries: []}`
  - `job` extra: `{"chunk": chunk, "requested": 4, "added": 0}` · ตอนจบ `added = got` · `job.step` เป็น `"mcq"` แล้วตามด้วย `"tf"`

- [ ] **Step 1: เขียนเทสต์**
  - เครื่องมือ: `FakeFirestore` + `fake_transactional` + ตัวออกข้อปลอมแบบ `FakeGen` (`tests/test_doc_quiz.py:38`)
  - ก่อนทุกเทสต์: สร้างเอกสาร แล้วส่งข้อสอบหลักแบบตอบผิด ให้มีช่วงที่พลาด
  - `test_read_chunk_returns_one_box_with_text` — `box["no"] == 2` และ `box["text"]` ตรงกับ `read_chunks(...)[1]["text"]`
  - `test_read_chunk_missing_raises_corrupt`
  - `test_start_only_for_weak_chunk`
    - ช่วงที่ทำได้ดี → `ReviewError.code == "review_not_allowed"`
    - ช่วงที่พลาด → ได้ `job_id`
  - `test_generates_from_one_box_mcq_then_tf_fixed_settings`
    - `gen.calls` มี 2 ครั้ง: ครั้งแรก `req.type == "mcq"`, `count == 2` · ครั้งที่สอง `"tf"`, `count == 2`
    - ทั้งสองครั้ง: `mode == "source"`, `difficulty == "medium"`, `choices == 4`, `len(boxes) == 1`, `boxes[0]["no"] == chunk`
  - `test_existing_includes_main_and_review_and_new_mcq`
    - `existing` ครั้งแรก = ข้อหลักทุกข้อ + ข้อทบทวนเดิม
    - ครั้งที่สอง = ของครั้งแรก + ปรนัย 2 ข้อที่เพิ่งได้
  - `test_entry_created_with_four_questions`
    - `ranges[str(chunk)]`: `got == 4`, `status == "open"`, `firstTryCorrect is None`
    - ทุกข้อ `tries == []` และ `draft is None`
    - `job.added == 4`
  - `test_partial_three_of_four` — ตัวปลอมให้ถูก/ผิดแค่ 1 ข้อ → `got == 3`
  - `test_zero_questions_fails_and_keeps_right`
    - ตัวปลอมให้ 0 ข้อทั้งสองรอบ → `job.status == "error"`, `errorCode == "no_new_questions"`, ไม่มีรายการ และกดใหม่ได้
    - ถ้า `ai_errors >= ai_calls` → `errorCode == "ai_failed"`
  - `test_second_press_same_chunk_rejected` (Review Focus 3)
    - ได้รายการแล้วกดซ้ำ → 409
    - กดขณะงานยังรันอยู่ → `claim` คืน `running` และไม่เริ่มงานใหม่
  - `test_close_does_not_overwrite_existing_entry` (Review Focus 3) — ใส่ `ranges[str(chunk)]` ลงช่องก่อนปิดงาน → ปิดงานแล้วรายการเดิมไม่ถูกทับ
  - `test_chunk_without_topics_still_works` (Review Focus 4) — ตั้ง `topics=None` ในกล่อง → รายการได้ `topics == []`
  - `test_chunk_good_in_new_round_rejected` (Review Focus 3) — พลาดรอบ 1 → retake แล้วตอบถูกหมด ส่งรอบ 2 → กดทบทวนช่วงนั้นได้ 409
- [ ] **Step 2: รันให้เห็นว่าพัง** `.venv/Scripts/python.exe -m pytest tests/test_review.py -v` → FAIL
- [ ] **Step 3: เขียนโค้ดตาม Interfaces และ spec ข้อ 5.3 / 5.6**
  - ใน `_work`
    - อ่าน `existing` จากช่อง quiz และช่อง review
    - ห่อ `step` ที่ส่งเข้า `generate` ให้เป็น `"mcq"` / `"tf"`
    - ไม่ได้ข้อเลย → `js.JobError` ด้วยกติกาเดียวกับ `doc_quiz.py:223-226`
  - apply ตอนปิดงาน: ถ้ามี `ranges[str(chunk)]` อยู่แล้ว ห้ามเขียนทับ
- [ ] **Step 4: รันให้ผ่าน** คำสั่งเดิม → PASS

### Task 6: บันทึกคำตอบ · ตรวจ · ตอบใหม่

**Files:**
- Modify: `app/review/review_service.py`
- Test: `tests/test_review.py`

**Interfaces:**
- Consumes: `analysis.review_pending` (Task 1) · `doc_quiz._valid_answer` (ของเดิม · ผิดรูปโยน `QuizError("bad_answer")` ให้แปลงเป็น `ReviewError` รหัสเดียวกัน)
- Produces
  - `save_draft(uid, doc_id, chunk: int, answers: Dict[str, Optional[str]]) -> None`
    - ข้อที่ `tries` ไม่ว่าง → 409 `question_locked`
    - qid ไม่มี → 404 `unknown_question`
    - คำตอบผิดรูป → 400 `bad_answer`
    - ไม่มีรายการของช่วง → 404 `not_found`
  - `check(uid, doc_id, chunk) -> Dict` (คืนรายการของช่วง)
    - ทุกข้อที่ `tries` ว่างต้องมี `draft` ขาดข้อไหน → 400 `incomplete`
    - ผ่านแล้ว: ย้าย `draft` ไปเป็น `tries[0]` ล้าง `draft` และตั้ง `firstTryCorrect`
    - ตรวจไปแล้วกดตรวจอีก → 409 `already_checked`
  - `retry(uid, doc_id, chunk, qid: str, answer: str) -> Dict`
    - ได้เฉพาะปรนัยที่ตรวจแล้ว และคำตอบล่าสุดยังผิด
    - `answer` ต้องไม่อยู่ใน `tries`
    - ไม่ผ่าน → 409 `retry_not_allowed`
  - การจบ
    - เงื่อนไข: ปรนัยทุกข้อมีคำตอบล่าสุดถูก และถูก/ผิดทุกข้อมี `tries` 1 ตัว
    - จบแล้วตั้ง `status = "done"` และ `finishedAt`
    - ใน transaction เดียวกัน เขียนปก `reviewPending = review_pending(analysis, ranges)` (อ่านช่อง quiz ด้วย `tx` ก่อนเขียน)

- [ ] **Step 1: เขียนเทสต์**
  - `test_draft_save_clear_and_lock`
    - บันทึก `"ข"` → `draft == "ข"`
    - ส่ง `None` → `draft is None`
    - หลัง `check` บันทึกอีก → `question_locked`
    - คำตอบ `"ซ"` → `bad_answer`
  - `test_check_requires_all_drafts` — ขาด 1 ข้อ → `incomplete` และข้อมูลไม่เปลี่ยน
  - `test_check_moves_drafts_and_counts_first_try`
    - ตอบถูก 3 ผิด 1 (ผิดที่ปรนัย) → `firstTryCorrect == 3`
    - ทุกข้อ `draft is None` และ `len(tries) == 1`
    - `status == "open"`
  - `test_retry_rules`
    - ปรนัยที่ผิด ตอบตัวเดิมซ้ำ → `retry_not_allowed`
    - ตอบตัวใหม่ที่ยังผิด → `len(tries) == 2`
    - ข้อถูก/ผิด → `retry_not_allowed`
    - ปรนัยที่ถูกแล้ว → `retry_not_allowed`
  - `test_done_when_all_mcq_right_and_updates_cover`
    - ก่อนจบ ปก `reviewPending == n`
    - retry จนถูก → `status == "done"` มี `finishedAt` และปก `reviewPending == n - 1`
  - `test_tf_wrong_still_finishes` — ตอนตรวจ ถูก/ผิดผิด แต่ปรนัยถูกหมด → `done` ทันทีหลัง `check`
  - `test_main_job_after_review_done_keeps_pending` (Review Focus 2) — ทบทวนจบ แล้วรันงานออกข้อสอบหลัก → ปก `reviewPending` ไม่เปลี่ยน
- [ ] **Step 2: รันให้เห็นว่าพัง** → FAIL
- [ ] **Step 3: เขียนโค้ด** — ทุกฟังก์ชันใช้ `js._in_transaction` แบบ `doc_quiz.save_answers` (`doc_quiz.py:268`)
- [ ] **Step 4: รันให้ผ่าน** → PASS

### Task 7: ทาง API ของข้อทบทวน

**Files:**
- Create: `app/review/routes.py`, `app/review/models.py`
- Modify: `app/main.py` (ต่อ router ข้อทบทวน prefix `/documents` tags `["review"]` แบบเดียวกับ quiz)
- Test: `tests/test_review.py`

**Interfaces:**
- Produces (spec ข้อ 5.7)
  - `GET /documents/{docId}/review` → `ReviewOut {job, ranges}`
  - `POST /documents/{docId}/review/jobs` body `{chunk}` → `ReviewOut` และเมื่อได้ `job_id` ให้ `background_tasks.add_task(review_service.run, ...)`
  - `PATCH /documents/{docId}/review/{chunk}/draft` body `{qid: คำตอบ|null}` → `{"ok": true}`
  - `POST /documents/{docId}/review/{chunk}/check` → `ReviewRangeOut`
  - `POST /documents/{docId}/review/{chunk}/retry` body `{qid, answer}` → `ReviewRangeOut`
  - `ReviewError` → `HTTPException(status, {"code", "message"})`

- [ ] **Step 1: เขียนเทสต์** (ใช้ `TestClient` + `dependency_overrides` แบบ `tests/test_doc_quiz.py:320`)
  - `test_review_api_round_trip`
    - GET ตอนยังว่าง → `{"job": None, "ranges": {}}`
    - POST jobs → GET ได้ 4 ข้อ และไม่มี `jobId`
    - PATCH draft ทุกข้อเป็นคำตอบที่ถูก → check → `status == "done"`, `firstTryCorrect == 4`
  - `test_review_api_errors` — เอกสารไม่มี → 404 · `{"chunk": "x"}` → 400 · ช่วงที่ทำได้ดี → 409
- [ ] **Step 2: รันให้เห็นว่าพัง** → FAIL
- [ ] **Step 3: เขียนโค้ด**
- [ ] **Step 4: รันให้ผ่าน** `.venv/Scripts/python.exe -m pytest` ทั้งหมด → PASS · `tools/check_prompt.py` → 6/6
- [ ] **Step 5: จุดหยุด ขั้น 3** รอเจ้าของ commit เอง

---

# ขั้น 4 — หน้าเว็บ: ปุ่มและหน้าทบทวน

### Task 8: `features/review/api.ts` + `state.ts`

**Files:**
- Create: `frontend/src/features/review/api.ts`, `frontend/src/features/review/state.ts`

**Interfaces:**
- Consumes: `useJobQuery`, `useStartJob` (`shared/api/job.ts:32,62`) · `api`, `errorCode` (`shared/api/client`) · `AnalysisRange` (Task 3)
- Produces
  - types
    - `ReviewQuestion` = `{ qid; type; question; choices; answer; explain; draft: string | null; tries: string[] }`
    - `ReviewRange` ตาม spec ข้อ 5.6
    - `ReviewJob = Job & { chunk?: number; requested?: number; added?: number }`
    - `DocReview = { job: ReviewJob | null; ranges: Record<string, ReviewRange> }`
  - `reviewKeys = { one: (docId: string) => ["review", docId] as const }`
  - hooks และฟังก์ชัน
    - `useReview(docId)` — ใช้ `useJobQuery` (ถามซ้ำเฉพาะตอนงานกำลังทำ)
    - `useStartReview(docId)` — ตัวแปรคือ `chunk: number`
    - `useReviewDraft(docId, chunk)` → `{ choose(qid, ans), flush(), error }` เลียนแบบ `useAnswer` (`features/quiz/api.ts:141`) แต่แก้ `ranges[chunk].questions[].draft`
    - `checkReview(docId, chunk)` · `retryReview(docId, chunk, qid, answer)`
  - `state.ts`
    - `type ReviewButton = "start" | "running" | "busy" | "error" | "continue" | "done" | "none"`
    - `reviewButton(r: AnalysisRange, review: DocReview | undefined): ReviewButton` ตามตาราง spec ข้อ 5.4 โดยเช็กตามลำดับนี้
      1. `r.status === "good"` → `"none"`
      2. มีรายการของช่วงนี้: `status === "done"` → `"done"` · ไม่งั้น `"continue"`
      3. งานกำลังทำ: `job.chunk === r.chunk` → `"running"` · ช่วงอื่น → `"busy"`
      4. งานพังและ `job.chunk === r.chunk` → `"error"`
      5. ที่เหลือ → `"start"`
    - `questionDone(q: ReviewQuestion): boolean` · `rangeDone(r: ReviewRange): boolean`

- [ ] **Step 1:** เขียนตาม Interfaces
- [ ] **Step 2: เช็ก** lint + build ผ่าน

### Task 9: ปุ่มในกล่อง + หน้าทบทวน

**Files:**
- Create: `frontend/src/features/review/ReviewScreen.tsx`
- Modify: `frontend/src/features/quiz/QuizScreen.tsx`
  - โหลด `useReview`
  - state `reviewChunk: number | null` (มีค่า = โชว์ `ReviewScreen` แทนเนื้อในแท็บ · ตั้งกลับเป็น null = กลับไปที่เดิม)
  - ส่ง `renderAction` ให้ `AnalysisBox`

**Interfaces:**
- Consumes: `AnalysisBox.renderAction` (Task 3) · ทุกอย่างใน Task 8 · `JOB_REASON` (`QuizScreen.tsx:29`) · `RunningState` / `ErrorState` (`shared/ui/StatusBox.tsx`)
- Produces: `ReviewScreen({ docId, chunk, onBack }: { docId: string; chunk: number; onBack: () => void })`

- [ ] **Step 1: ปุ่มตามค่าของ `reviewButton(...)`**

  | ค่า | ปุ่ม / ข้อความ |
  |---|---|
  | `start` | [ทบทวน] → `useStartReview` |
  | `running` | "กำลังออกข้อทบทวน…" กดไม่ได้ |
  | `busy` | [ทบทวน] กดไม่ได้ + "รอข้อทบทวนช่วงอื่นเสร็จก่อน" |
  | `error` | เหตุผลจาก `JOB_REASON` + [ลองใหม่] |
  | `continue` | [ทบทวนต่อ] → `setReviewChunk(chunk)` |
  | `done` | [ทบทวนแล้ว] + "ครั้งแรกถูก {firstTryCorrect}/{got}" → `setReviewChunk(chunk)` |
  | `none` | ไม่มีปุ่ม |

- [ ] **Step 2: ทำ `ReviewScreen` ตาม spec ข้อ 5.2 / 5.5**
  - ส่วนหัว
    - ปุ่ม "← กลับไปผลวิเคราะห์"
    - "ทบทวน {label} · {topics}"
    - จำนวนข้อ: "ได้ {got} ข้อ (ปรนัย x · ถูก/ผิด y)" หรือ "ได้ {got} จาก 4 ข้อ เนื้อหาช่วงนี้สั้น"
  - ก่อนตรวจ
    - เลือกคำตอบ = `useReviewDraft.choose`
    - ปุ่ม "ตรวจคำตอบ" กดได้เมื่อทุกข้อมี `draft` แล้ว · กดแล้ว `await flush()` ก่อนเรียก `checkReview`
  - หลังตรวจ
    - ปรนัยที่ผิด: ตัวเลือกที่อยู่ใน `tries` ขีดฆ่าและกดไม่ได้ · กดตัวอื่น = เรียก `retryReview` ทันที
    - ถูก/ผิดที่ผิด: โชว์คำตอบที่ถูก + คำอธิบายทันที
  - ตอนจบ (`status === "done"`)
    - กล่อง "ทบทวนเสร็จแล้ว · ครั้งแรกถูก {firstTryCorrect} จาก {got} ข้อ"
    - คำอธิบายทุกข้อ
    - ข้อความ "อยากรู้ว่าดีขึ้นไหม กด 'ทำข้อสอบใหม่' แล้วดูผลวิเคราะห์อีกครั้ง"
  - ช่วงที่ "ทบทวนแล้ว" เปิดมาเป็นแบบอ่านอย่างเดียวในหน้านี้ (ไม่มีปุ่มตรวจ)
  - ใช้ `ReviewList` / `VERDICT` / `Answer` จาก `QuizReview.tsx` ซ้ำได้ (export เพิ่มถ้าจำเป็น)
- [ ] **Step 3: อัปเดตข้อมูลที่จำไว้**
  - หลัง `check` / `retry` สำเร็จ → `setQueryData(reviewKeys.one(docId), ...)` ด้วยรายการที่ได้กลับมา
  - หลังกดส่งข้อสอบหลัก และหลังทบทวนจบ → `invalidateQueries({ queryKey: ["progress"] })`
- [ ] **Step 4: เช็ก** lint + build ผ่าน
- [ ] **Step 5: ลองบนเว็บ** (ขอ OK เจ้าของก่อน เพราะออกข้อทบทวน 1 ครั้ง)
  - กด [ทบทวน] → เห็นขั้น "ออกปรนัย → ออกถูก/ผิด" → ได้ 4 ข้อ
  - เลือกคำตอบ 2 ข้อแล้วรีเฟรช → คำตอบยังอยู่
  - ตรวจ → ตอบปรนัยใหม่จนถูก → จบ → ปุ่มเป็น [ทบทวนแล้ว] และเปิดดูแบบอ่านอย่างเดียวได้
  - จับภาพจอให้เจ้าของดู
- [ ] **Step 6: จุดหยุด ขั้น 4** รอเจ้าของดู แล้ว commit เอง

---

# ขั้น 5 — หน้าความก้าวหน้า

### Task 10: `GET /progress`

**Files:**
- Create: `app/progress/__init__.py`, `app/progress/progress_service.py`, `app/progress/routes.py`, `app/progress/models.py`
- Modify: `app/db/documents.py` (เพิ่ม `stream_covers`) · `app/main.py` (ต่อ router prefix `/progress` tags `["progress"]`)
- Test: `tests/test_progress.py`

**Interfaces:**
- Produces
  - `documents.stream_covers(uid: str, fields: List[str], db=None) -> List[Tuple[str, Dict]]` · อ่านทุกปกด้วย `select(fields)` ไม่แบ่งหน้า
  - `progress_service.summarize(covers: List[Tuple[str, Dict]]) -> Dict` (ฟังก์ชันล้วน)
    - คืน `{totals: {books, score, total, pending}, needReview: [...], books: [...]}` ตามรูปใน spec ข้อ 6.2
    - นับเฉพาะเล่มที่ `quizStats.submitCount > 0`
    - `needReview` = เล่มที่ `reviewPending > 0` · เรียง `pending` มากไปน้อย ถ้าเท่ากันเรียง `updatedAt` ใหม่ไปเก่า
    - `books` เรียง `updatedAt` ใหม่ไปเก่า
    - `trend`: เทียบ % ของ `lastFull` กับ `prevFull` → `"up"` / `"down"` · เท่ากัน หรือขาดข้างใดข้างหนึ่ง → `None`
    - ช่องที่ไม่มีใช้ `0` / `None`
  - `progress_service.get_progress(uid: str) -> Dict`
  - `ProgressOut` (pydantic)

- [ ] **Step 1: เขียนเทสต์**
  - `test_summarize_totals_and_lists` — 3 เล่ม (ส่งแล้ว 2 · ไม่เคยส่ง 1)
    - `books == 2`
    - `score/total` = ผลรวม `lastScore/lastTotal` · `pending` = ผลรวม
    - เล่มที่ไม่เคยส่งไม่อยู่ในรายการ
  - `test_need_review_sorting` — pending 1 กับ 3 → เล่มที่ 3 มาก่อน · ถ้าเท่ากันเรียงตาม `updatedAt`
  - `test_trend` — 80→90 `"up"` · 90→80 `"down"` · 80→80 `None` · ไม่มี `prevFull` → `None`
  - `test_old_cover_without_new_fields` (Review Focus 1) — ปกไม่มี `reviewPending` / `lastFull` → ไม่พัง และใช้ค่าเริ่มต้น
  - `test_progress_api`
    - `GET /progress` ผ่าน `TestClient` → 200 และรูปข้อมูลตาม `ProgressOut`
    - ไม่ได้ล็อกอิน → ได้รหัสเดียวกับทางอื่นที่ต้องล็อกอิน
- [ ] **Step 2: รันให้เห็นว่าพัง** → FAIL
- [ ] **Step 3: เขียนโค้ด**
- [ ] **Step 4: รันให้ผ่าน** pytest ทั้งหมด → PASS

### Task 11: หน้า `/progress` + เมนู

**Files:**
- Create: `frontend/src/app/progress/page.tsx` — ครอบ `<RequireAuth>` แบบ `frontend/src/app/docs/page.tsx` · `metadata.title = "ความก้าวหน้า | EduGen"`
- Create: `frontend/src/features/progress/api.ts` — `type Progress` ตาม `ProgressOut` · `getProgress()` · `useProgress()` ใช้ `useQuery` key `["progress"]`
- Create: `frontend/src/features/progress/ProgressScreen.tsx`
- Modify: `frontend/src/shared/layout/TopBar.tsx` — เพิ่มต่อจากบรรทัด `:33`: `<Link className={NAV} href="/progress" aria-current={current("/progress")}>ความก้าวหน้า</Link>`

- [ ] **Step 1: ทำหน้าตาม spec ข้อ 6.2**
  - การ์ด 3 ช่อง: "ทำข้อสอบแล้ว {books} เล่ม" · "ถูก {score} จาก {total} ข้อ ({%})" · "รอทบทวน {pending} ช่วง"
  - ส่วน "ควรทบทวน" (ซ่อนเมื่อว่าง) ปุ่ม [ไปทบทวน] → `/docs/{docId}/quiz?view=analysis`
  - ส่วน "ทุกเล่มที่ทำข้อสอบแล้ว" ปุ่ม [ดูข้อสอบ] → `/docs/{docId}/quiz`
  - ▲▼ มีคำอ่านสำหรับโปรแกรมอ่านจอ
  - สภาพอื่น
    - ยังไม่เคยทำข้อสอบเล่มไหน: "ยังไม่ได้ทำข้อสอบ" + ปุ่มไป "เอกสารของฉัน"
    - กำลังโหลด: `Skeleton`
    - โหลดพัง: `ErrorState` + ปุ่มลองใหม่
  - หน้าตาตาม 02-ui-design (พื้นขาว การ์ดขอบหนา)
- [ ] **Step 2: เช็ก** lint + build ผ่าน
- [ ] **Step 3: ลองบนเว็บ** (ใช้ข้อมูลจากขั้น 2 และ 4 ไม่ต้องเรียก AI เพิ่ม)
  - เมนูมี 3 ปุ่ม และปุ่มของหน้าที่อยู่มีขีดใต้
  - ตัวเลขตรงกับเล่มจริง
  - [ไปทบทวน] พาไปกล่องผลวิเคราะห์ได้ แม้เล่มนั้นยังมีข้อค้าง
  - จับภาพจอ
- [ ] **Step 4: จุดหยุด ขั้น 5** รอเจ้าของดู แล้ว commit เอง

---

# ขั้น 6 — เอกสาร + เช็กทั้งระบบ

### Task 12: อัปเดตเอกสาร และลองวงจรครบ

**Files:**
- Modify: `docs/redesign/01-db-design.md` — ช่องใหม่ตาม spec ข้อ 7 + `reviewPending` บนปก
- Modify: `docs/redesign/03-code-map.md` — `app/quiz/analysis.py`, `app/review/`, `app/progress/` และไฟล์หน้าเว็บใหม่
- Modify: `docs/redesign/04-frontend-notes.md` — บันทึกรอบนี้ + รายการรูปหน้าจอที่ต้องถ่ายใหม่ไปใส่เล่ม/สไลด์
- Modify: `docs/redesign/05-plan07-design.md` — หัวเอกสาร: สถานะ = ทำเสร็จแล้ว

- [ ] **Step 1:** อัปเดตเอกสารทั้ง 4 ไฟล์
- [ ] **Step 2: เช็กทั้งหมด** pytest ผ่านทั้งหมด · `tools/check_prompt.py` 6/6 · lint + build ผ่าน
- [ ] **Step 3: ลองวงจรเต็ม 1 รอบบนเว็บ** (ขอ OK เจ้าของเรื่องค่า AI)
  - ส่ง → ผลวิเคราะห์ → ทบทวน → ทำใหม่ → ส่ง
  - กราฟมีแท่ง "ทำทั้งชุด" 2 แท่ง
  - หน้าความก้าวหน้าขึ้น ▲ หรือ ▼ ถูกต้อง
  - ลบเอกสารนั้น แล้วเช็กว่า `slots/review` หายไปด้วย
- [ ] **Step 4: จุดหยุด ขั้น 6** สรุปให้เจ้าของ: ทำอะไรไปบ้าง · เทสต์กี่ข้อ · ค่า AI ที่ใช้ลองจริง · อะไรยังไม่ได้เช็ก
