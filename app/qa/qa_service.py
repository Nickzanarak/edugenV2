import re
from typing import List

from fastapi import HTTPException

from app.shared.config import settings
from app.shared.ai_service import client
from app.chunking.chunking import build_chunk_index, chunk_page_range
from app.shared.timing import timed
from app.chunking.chunking import build_chunks_semantic as build_chunks

AI_MODEL = settings.AI_MODEL
# จำนวนก้อนสูงสุดที่จะหยิบมาตอบ 1 คำถาม
MAX_PICKED_CHUNKS = 3

# ใช้ดึงเลขหน้าจากป้าย [หน้า X] ในเนื้อหา
_PAGE_NUM_RE = re.compile(r"\[หน้า\s*(\d+)\]")
# เศษที่ Luna บางทีทิ้งไว้ท้ายคำตอบ เช่น "】【。" (วงเล็บและจุดแบบจีน)
_TAIL_JUNK = r"[\s】【。]*"
# ใช้จับบรรทัด [หน้าอ้างอิง: 1,3] ที่ AI เขียนต่อท้ายคำตอบ
# Luna บางทีเขียนเป็น 【หน้าอ้างอิง: 33】 ติดท้ายประโยคโดยไม่ขึ้นบรรทัดใหม่ จึงรับวงเล็บทั้ง [ ] และ 【 】
_REF_LINE_RE = re.compile(r"[\[【]\s*หน้าอ้างอิง\s*[:：]\s*([\d\s,\-–]+)[\]】]" + _TAIL_JUNK + r"$")
_TAIL_JUNK_RE = re.compile(_TAIL_JUNK + r"$")


class QAService:
    @staticmethod
    def _split_ref_line(text: str):
        """แยกบรรทัด [หน้าอ้างอิง: ...] ท้ายคำตอบออกมา
        คืน (คำตอบที่ตัดบรรทัดนั้นออกแล้ว, รายการเลขหน้า)
        ถ้า AI ไม่ได้เขียนบรรทัดนี้ จะคืนคำตอบเดิมกับรายการว่าง
        เศษ 】【。 ท้ายคำตอบตัดทิ้งเสมอ
        """
        text = text.strip()
        m = _REF_LINE_RE.search(text)
        if not m:
            return _TAIL_JUNK_RE.sub("", text), []
        pages = sorted({int(n) for n in re.findall(r"\d+", m.group(1))})
        cleaned = _TAIL_JUNK_RE.sub("", text[:m.start()])
        return cleaned, pages

    @staticmethod
    def _format_pages(pages: List[int]) -> str:
        """จัดรูปแบบเลขหน้าให้อ่านง่าย เช่น [1] -> 'หน้า 1', [1,3] -> 'หน้า 1, 3'"""
        if not pages:
            return ""
        return "หน้า " + ", ".join(str(p) for p in pages)

    @staticmethod
    def _pick_chunks(index_text: str, question: str, total: int) -> List[int]:
        """ให้ AI ดูสารบัญ แล้วบอกว่าคำถามนี้น่าจะอยู่ก้อนไหน (คืนเป็นเลขก้อน เริ่มที่ 1)"""
        prompt = f"""
ด้านล่างคือสารบัญของเอกสาร แบ่งเป็นก้อน ๆ พร้อมตัวอย่างเนื้อหาต้นก้อน
จงเลือกก้อนที่ "น่าจะมีคำตอบ" ของคำถามมากที่สุด ไม่เกิน {MAX_PICKED_CHUNKS} ก้อน

- ตอบเป็นตัวเลขก้อนเท่านั้น คั่นด้วยจุลภาค เช่น: 2,5
- ถ้าไม่แน่ใจ ให้เลือกก้อนที่ใกล้เคียงที่สุด ห้ามตอบว่าไม่มี
- เลือกได้เฉพาะเลข 1 ถึง {total}

สารบัญ:
{index_text}

คำถาม: {question}

ตอบ (เลขก้อนเท่านั้น):
"""
        try:
            r = client.chat.completions.create(
                model=AI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
            )
            raw = (r.choices[0].message.content or "").strip()

            #แปลงคำตอบเป็นเลขก้อน
            nums = [int(n) for n in re.findall(r"\d+", raw)]  # ดึงตัวเลขทุกตัวในคำตอบ
            picked = [n for n in nums if 1 <= n <= total][:MAX_PICKED_CHUNKS] # เก็บเฉพาะเลขที่มีก้อนจริง เอาไม่เกิน 3 ตัวแรก
            return picked or [1] # ไม่ได้สักตัว → ใช้ก้อน 1

        except Exception:
            # เลือกไม่ได้ → ใช้ก้อนแรกไปก่อน ดีกว่าล้ม
            return [1]

    @staticmethod
    def answer(context: str, question: str) -> dict:
        ctx = (context or "").strip()
        q = (question or "").strip()

        if not ctx or not q:  #ถ้าเนื้อหาหรือคำว่าง ตอบ 400 
            raise HTTPException(400, "context/question ว่าง")

        #(รายการก้อน)
        chunks = build_chunks(ctx) #ส่งเนื้อหาไปให้ build_chunks ใน chunking.py
        if not chunks:
            raise HTTPException(400, "context ว่าง")

        # เนื้อหาที่ผู้ใช้พิมพ์เองไม่มีป้าย [หน้า X] จึงไม่ควรแสดงแหล่งอ้างอิง
        # (ต้องเช็คจากข้อความต้นฉบับ เพราะตัวแบ่งก้อนจะใส่ "หน้า 1" ให้อัตโนมัติ)  
        has_page_labels = "[หน้า" in ctx  #จดไว้ว่าเนื้อหามีป้ายหน้าไหม (มาจาก PDF → มีป้าย → True) (พิมพ์เอง → ไม่มีป้าย → False) ถ้าพิมเนื้อหาเข้ามาเองจะไม่แสดงป้ายอิงอิง

        #(มีมากกว่า 1 ก้อนไหม)
        #กรณีที่มีแค่ก้อนเดียว (ใช้ทั้งก้อนนั้น)
        if len(chunks) == 1:
            # เอกสารสั้น — ส่งทั้งหมดเลย ไม่ต้องเลือกก้อน
            source_text = chunks[0] # chunks มีตัวเดียว คือตัวที่ 0
            source_note = chunk_page_range(chunks[0]) #อ่านช่วงหน้าของก้อน เก็บไว้เป็นหน้าอ้างอิงสำรอง  (chunk_page_range หาป้าย [หน้า X] ทุกตัวในก้อน แล้วเอาเลขน้อยสุดกับมากสุด)

        #กรณีที่มีมากกว่า 1 ก้อน (ทำสารบัญของก้อน)
        else:
            # เอกสารยาว ให้ AI เลือกก้อนที่เกี่ยวข้องก่อน แล้วค่อยส่ง "เนื้อหาเต็ม" ของก้อนนั้นไปตอบ
            index_text = build_chunk_index(chunks) #ทำสารบัญย่อ คัดออกมา 400 ตัวแรกของแต่ละก้อน

            #(ส่งให้ AI เลือกก้อนที่เกี่ยวกับคำถามนั้น)
            with timed("qa: pick chunks", f"จาก {len(chunks)} ก้อน"):
                picked = QAService._pick_chunks(index_text, q, len(chunks))  # ส่งสารบัญ + คำถาม + จำนวนก้อน

            selected = [chunks[i - 1] for i in picked]  # Ex ก้อน 2 = chunks[1] (รายการนับจาก 0)
            source_text = "\n\n".join(selected)         # ต่อเนื้อหาเต็มของทุกก้อนที่เลือก
            ranges = ", ".join(chunk_page_range(c) for c in selected) # หาช่วงหน้าของทุกก้อนที่เลือก แล้วต่อกันด้วย ", "
            source_note = ranges                        # เก็บไว้ในชื่อ source_note

        # รายการเลขหน้าที่อยู่ในเนื้อหาที่ส่งให้ AI จริง — ใช้ตรวจว่า AI ไม่ได้มั่วเลขหน้า (AI ตอบจากเนื้อหาเต็ม + ระบุหน้าอ้างอิง)
        pages_in_source = {int(n) for n in _PAGE_NUM_RE.findall(source_text)} #จดว่าเนื้อหาที่จะส่งมีหน้าไหนบ้าง (ดึงเลขจากป้าย [หน้า X] ทุกตัวใน source_text ถ้าส่งก้อน 2 ไป จะได้ {4, 5, 6} เก็บไว้ตรวจว่า AI มั่วเลขหน้าไหม)

        #(prompt ให้ AI ตอบจากเนื้อหาเต็ม)
        prompt = f"""
ตอบคำถามโดยอ้างอิง "เฉพาะ" เนื้อหาที่ให้ด้านล่างเท่านั้น
- ตอบให้ละเอียด ครบถ้วน อ้างอิงข้อมูลจริงในเนื้อหา
- ห้ามใส่ป้าย [หน้า X] หรือเลขหน้าปนลงไปในเนื้อคำตอบ
- ถ้าไม่พบคำตอบจริง ๆ ให้ตอบว่า: ไม่พบในเนื้อหาที่ให้มา

เมื่อตอบเสร็จแล้ว ให้ขึ้นบรรทัดใหม่บรรทัดสุดท้าย เขียนเลขหน้าที่ใช้ตอบในรูปแบบนี้เท่านั้น
[หน้าอ้างอิง: 1,3]
โดยดูจากป้าย [หน้า X] ที่กำกับอยู่เหนือข้อความที่คุณหยิบมาตอบ
ถ้าใช้หน้าเดียวก็เขียนเลขเดียว เช่น [หน้าอ้างอิง: 2]

เนื้อหา:
{source_text}

คำถาม: {q}
ตอบ:
"""
        try:
            with timed("qa: answer", f"{len(source_text)} ตัวอักษร"):
                res = client.chat.completions.create(
                    model=AI_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.15,
                )
            raw_answer = (res.choices[0].message.content or "").strip()

            # แยกบรรทัด [หน้าอ้างอิง: ...] ออกจากคำตอบ
            # ถ้า AI ระบุหน้ามาถูกต้อง จะใช้เลขหน้านั้นแทนช่วงหน้าทั้งก้อน (แม่นกว่า)
            answer_text, ai_pages = QAService._split_ref_line(raw_answer)

            #ตรวจเลขจากที่ AI บอก
            valid_pages = [p for p in ai_pages if p in pages_in_source] # เก็บเฉพาะหน้าที่มีอยู่จริงในเนื้อหาที่ส่งไป
            if valid_pages:
                source_note = QAService._format_pages(valid_pages) # ใช้หน้าที่ AI บอกแทนช่วงหน้าทั้งก้อน

            # ไม่มีป้ายหน้าจริง (เช่นผู้ใช้พิมพ์เอง) → ไม่ต้องแสดงแหล่งอ้างอิง
            if not has_page_labels or source_note == "ไม่ระบุหน้า":
                source_note = ""
            return {"answer": answer_text, "source": source_note} #ส่งกลับ

        except Exception as e:
            raise HTTPException(500, f"QA failed: {e}") from e