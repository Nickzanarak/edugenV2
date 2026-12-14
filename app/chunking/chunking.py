"""
ตัวช่วยเรื่องป้าย [หน้า X] ที่ระบบใหม่ยังใช้
- build_page_index   สารบัญย่อหน้าละ 160 ตัวอักษร ให้ AI หาขอบเขตเรื่อง (topic_chunker.py)
- build_chunk_index  สารบัญเรื่องละ 400 ตัวอักษร ให้ AI เลือกเรื่องตอนถาม-ตอบ (doc_qa.py)
- chunk_page_range   ช่วงหน้าของก้อน (doc_qa.py)
- sample_across_document  เลือกเนื้อหากระจายทั้งเอกสาร (prompt ข้อสอบโหมดปกติ quiz_service.py)

รอบ 4ค ลบตัวแบ่งก้อนเดิม (build_chunks, detect_topic_groups, build_chunks_semantic ≤ 8 ก้อน)
ที่ทางเดิม /summarize /quiz /qa ใช้ · ตัวแบ่งก้อนจริงตอนนี้คือ topic_chunker.py (≤ 15 เรื่อง)
ดูของเดิมได้ที่ tag v0.4.0
"""
import re
from typing import List, Tuple

# ความยาวตัวอย่างต่อหน้า ที่ส่งให้ AI ใช้หาขอบเขตเรื่อง
TOPIC_PREVIEW_CHARS = 160
# ความยาวตัวอย่างเนื้อหาที่ใช้ทำ "สารบัญ" ให้ AI เลือกก้อน
INDEX_PREVIEW_CHARS = 400

# แม่แบบสำหรับหาป้าย "[หน้า 5]" ในข้อความ
# (\d+) = ส่วนตัวเลข ซึ่งเป็นส่วนที่เราอยากได้
_PAGE_RE = re.compile(r"\[หน้า\s*(\d+)\]")


"""
split_by_pages(text: str)
เข้า:   "[หน้า 1]\nเซลล์...\n\n[หน้า 2]\nหัวใจ...\n\n[หน้า 3]\nปอด..."
        (ข้อความก้อนเดียว มีป้ายคั่นแต่ละหน้า)
ออก:    [(1, "เซลล์..."), (2, "หัวใจ..."), (3, "ปอด...")]
        (แยกเป็นรายการ แต่ละอันคือ (เลขหน้า, เนื้อหา))
"""
def split_by_pages(text: str) -> List[Tuple[int, str]]:
    t = (text or "").strip()
    if not t:
        return []

    matches = list(_PAGE_RE.finditer(t)) # หาป้าย [หน้า X] ทุกตัวในข้อความ

    # ไม่เจอป้ายเลย (เช่นผู้ใช้พิมพ์ข้อความเองแทนการอัปโหลด PDF)  จะนับทั้งก้อนเป็นหน้า 1
    if not matches:
        return [(1, t)]

    pages: List[Tuple[int, str]] = []

    # ถ้ามีข้อความก่อนป้ายแรก ให้ผูกไว้กับหน้าแรก
    if matches[0].start() > 0:
        lead = t[: matches[0].start()].strip()
        if lead:
            pages.append((0, lead))

    # ไล่ทีละป้าย: เนื้อหาของหน้านี้ = ตั้งแต่หลังป้ายนี้ จนถึงก่อนป้ายถัดไป
    for i, m in enumerate(matches):
        page_no = int(m.group(1)) # เลขหน้าจากป้าย
        start = m.end()           # จุดเริ่ม = ท้ายป้าย
        end = matches[i + 1].start() if i + 1 < len(matches) else len(t) # จุดจบ = หัวป้ายถัดไป ถ้าเป็นป้ายสุดท้ายก็ไปจนสุดข้อความ
        body = t[start:end].strip()
        if body:    
            pages.append((page_no, body)) # ถ้าหน้าว่างก็ไม่เก็บ
    return pages


def chunk_page_range(chunk: str) -> str:
    """อ่านว่าก้อนนี้ครอบคลุมหน้าไหนถึงหน้าไหน (ใช้แสดงในสารบัญ)"""
    nums = [int(n) for n in _PAGE_RE.findall(chunk)]
    if not nums:
        return "ไม่ระบุหน้า"
    lo, hi = min(nums), max(nums)
    return f"หน้า {lo}" if lo == hi else f"หน้า {lo}-{hi}"


def build_chunk_index(chunks: List[str]) -> str:
    """สร้าง 'สารบัญ' ของก้อนทั้งหมด เพื่อให้ AI เลือกว่าคำถามเกี่ยวกับก้อนไหน
    ใช้ช่วงหน้า + ตัวอย่างเนื้อหาต้นก้อน (ไม่เสียค่า AI เพิ่ม)
    """
    lines: List[str] = []
    for i, c in enumerate(chunks, start=1):                               # ไล่ทีละก้อน นับเลขเริ่มที่ 1
        preview = _PAGE_RE.sub("", c).strip().replace("\n", " ")          # ลบป้าย [หน้า X] + เปลี่ยนการขึ้นบรรทัดเป็นเว้นวรรค
        preview = preview[:INDEX_PREVIEW_CHARS]                           # ตัดเอาแค่ 400 ตัวอักษรแรกของก้อน
        lines.append(f"[ก้อน {i}] ({chunk_page_range(c)}) {preview}...")   # เขียนเป็น 1 รายการ
    return "\n\n".join(lines) # ต่อทุกรายการ คั่นด้วยบรรทัดว่าง

def sample_across_document(text: str, max_chars: int) -> str:
    """เลือกเนื้อหา "กระจายทั่วทั้งเอกสาร" ให้อยู่ในโควตา max_chars
    ต่างจากการตัดหัว (truncate) ที่เห็นแต่ช่วงต้นเอกสาร
    ใช้กับงานที่ส่งเนื้อหาทั้งก้อนให้ AI ไม่ได้ เช่น การสกัดหัวข้อและออกข้อสอบ
    """
    t = (text or "").strip()
    if not t:
        return ""
    if len(t) <= max_chars:
        return t

    pages = split_by_pages(t)
    if len(pages) <= 1:
        # ไม่มีป้ายหน้า (เช่นผู้ใช้พิมพ์เอง) → ตัดหัวตามปกติ
        return t[:max_chars]

    total = sum(len(b) for _, b in pages)
    avg = max(1, total // len(pages))
    keep_n = max(1, min(len(pages), max_chars // avg))

    step = len(pages) / keep_n
    idxs = sorted({int(i * step) for i in range(keep_n)})

    out: list = []
    used = 0
    for i in idxs:
        page_no, body = pages[i]
        piece = f"[หน้า {page_no}]\n{body}" if page_no > 0 else body
        if used + len(piece) > max_chars:
            piece = piece[: max(0, max_chars - used)]
        if not piece:
            break
        out.append(piece)
        used += len(piece)
        if used >= max_chars:
            break
    return "\n\n".join(out)


#ทำ "สารบัญย่อ" ให้ AI ดู โดยเอาแค่ตัวหนังสือช่วงต้นของแต่ละหน้ามา หน้าละ 1 บรรทัด 
""" จะได้แบบนี้
[
  (1, "บทที่ 1 เซลล์\n\nเซลล์คือหน่วยที่เล็กที่สุด......(ยาว 2,000 ตัว)"),
  (2, "ส่วนประกอบของเซลล์   ได้แก่ นิวเคลียส......"),
  (3, "บทที่ 2 หัวใจ\nหัวใจมี 4 ห้อง......"),
]
"""

#(ทำสารบัญย่อ)
def build_page_index(pages: List[Tuple[int, str]]) -> str:
    lines = []
    # ไล่ทีละหน้า
    for page_no, body in pages:

        # รวบช่องว่างกับการขึ้นบรรทัดใหม่ทั้งหมดให้เหลือเว้นวรรคเดียว แล้วตัดเอาแค่ 160 ตัวอักษรแรกของหน้า
        preview = " ".join(body.split())[:TOPIC_PREVIEW_CHARS]

        # เขียนเป็นบรรทัดแบบ "หน้า 3: ข้อความต้นหน้า..."
        lines.append(f"หน้า {page_no}: {preview}")
    return "\n".join(lines)
