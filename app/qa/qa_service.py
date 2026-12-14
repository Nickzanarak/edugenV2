"""ตัวแยกบรรทัด [หน้าอ้างอิง: ...] ท้ายคำตอบ + ตัวจัดรูปเลขหน้า — app/qa/doc_qa.py ยืมใช้

รอบ 4ค ลบทางเดิม /qa พร้อมตัวตอบเดิม (_pick_chunks, answer) · ดูของเดิมได้ที่ tag v0.4.0
"""
import re
from typing import List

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
