"""อ่าน PDF เป็นข้อความรายหน้า (ข้อความปกติ + หน้าที่มีรูปส่งให้ AI อ่านผ่าน vision)

ย้ายมาจาก reading/routes.py ในรอบ ข (2026-12-09) ให้ทั้งประตูเก่า /pdf/extract
และอัปโหลดแบบใหม่ (documents/) ใช้ตัวเดียวกัน

ที่เปลี่ยนจากเดิม (เจ้าของ OK 2026-12-09):
- vision พัง ลองใหม่ 1 ครั้ง ถ้ายังพังจดเลขหน้าไว้ใน vision_failed_pages (เดิมหายเงียบ)
- prompt vision เติม \\n ท้ายบรรทัด "เขียนให้กระชับ..." (เดิมไปติดกับข้อ 4)
"""
import asyncio
import base64
import time
from dataclasses import dataclass, field
from typing import List, Optional

from app.shared.config import settings
from app.shared.text import clean_text
from app.shared.timing import timed
from app.shared import ai_service

# หน้าไหนมีรูปที่กินพื้นที่เกินสัดส่วนนี้ของหน้า → ถือว่า "มีรูปที่มีเนื้อหา" → ส่งเข้า vision
IMAGE_AREA_THRESHOLD = 0.15
VISION_CONCURRENCY = 100  # ส่ง vision พร้อมกันได้ไม่เกินกี่หน้า (เดิม 20 · เจ้าของตั้ง 100 เมื่อ 2026-12-09: เพดานบัญชี Luna 2M TPM พอสำหรับผู้ใช้คนเดียว)
VISION_ATTEMPTS = 2       # ลองครั้งแรก + ลองใหม่ 1 ครั้ง

VISION_PROMPT = (
    "นี่คือหน้าหนึ่งจากเอกสารการเรียน ในหน้านี้มีรูปภาพ/ไดอะแกรม/แผนภาพประกอบ\n"
    "โปรดถอดเนื้อหาทั้งหมดในหน้านี้ออกมาเป็นข้อความ โดย:\n"
    "1. คัดข้อความปกติออกมาให้ครบ\n"
    "2. อธิบายสิ่งที่อยู่ในรูป/ไดอะแกรม/กราฟ ว่าสื่อถึงอะไร มีองค์ประกอบ ป้ายกำกับ ความสัมพันธ์อะไรบ้าง\n"
    "3. เชื่อมโยงรูปกับคำบรรยายใต้/ข้างรูป (ถ้ามี)\n"
    "ตอบเป็นข้อความล้วน ไม่ต้องมีหัวข้อ ไม่ต้องเกริ่น\n"
    "เขียนให้กระชับ ไม่เกิน 200 คำต่อหน้า เก็บเฉพาะสาระสำคัญ ห้ามบรรยายการออกแบบของภาพ\n"
    "4. ห้ามบรรยายลักษณะการออกแบบของภาพ (เช่น มีเส้นประ, ป้ายชัดเจน, เข้าใจง่าย) ให้ถอดเฉพาะ ความรู้/ข้อเท็จจริง ที่ภาพสื่อเท่านั้น\n"
    "5. ถ้าในภาพมีองค์ประกอบย่อยที่มีความหมาย ให้ระบุให้ครบทุกชิ้น อย่าข้าม"
)


class PdfReadError(Exception):
    """อ่าน PDF ไม่ได้ · code = รหัสสั้นให้หน้าเว็บแปลงเป็นข้อความไทย"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PdfPages:
    page_texts: List[str]                 # ข้อความของแต่ละหน้า (ตำแหน่ง 0 = หน้า 1) หน้าที่มีรูปถูกแทนด้วยคำบรรยายจาก vision
    page_count: int
    vision_pages: List[int] = field(default_factory=list)         # เลขหน้า (เริ่ม 1) ที่ส่ง vision
    vision_failed_pages: List[int] = field(default_factory=list)  # เลขหน้าที่ vision พังทั้ง 2 ครั้ง


def _page_has_large_image(page) -> bool:
    """เช็คว่าหน้านี้มีรูปที่ใหญ่พอจะเป็นเนื้อหา (ไม่ใช่โลโก้/ไอคอน)"""
    page_area = abs(page.rect.width * page.rect.height)  # พื้นที่ทั้งหน้า
    if page_area <= 0:
        return False

    for img in page.get_images(full=True):         # ไล่ดูทุกรูปที่ฝังอยู่ในหน้า
        try:
            rects = page.get_image_rects(img[0])   # รูปนี้วางอยู่ตรงไหนและขนาดเท่าไหร่
        except Exception:
            continue
        for r in rects:
            if abs(r.width * r.height) / page_area >= IMAGE_AREA_THRESHOLD:
                return True
    return False


def _render_page_png_b64(page) -> str:
    """แปลงทั้งหน้าเป็นภาพ PNG แล้วเข้ารหัส base64 (zoom 2 เท่าให้คมพออ่านออก)"""
    import fitz
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    return base64.b64encode(pix.tobytes("png")).decode("ascii")


def _call_vision(png_b64: str) -> str:
    """ยิง vision 1 ครั้ง (พังได้ ผู้เรียกจัดการเอง)"""
    r = ai_service.client.chat.completions.create(
        model=settings.AI_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": VISION_PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_b64}"}},
                ],
            }
        ],
        temperature=0.2,
    )
    return (r.choices[0].message.content or "").strip()


def describe_page_with_vision(png_b64: str, page_no: int) -> str:
    """ให้ AI อ่านภาพหน้า · พังหรือได้คำตอบว่าง ลองใหม่ 1 ครั้ง · พังทั้ง 2 ครั้งคืน "" """
    for attempt in range(1, VISION_ATTEMPTS + 1):
        try:
            desc = _call_vision(png_b64)
            if desc:
                return desc
            print(f"[VISION] หน้า {page_no} ครั้งที่ {attempt}: คำตอบว่าง", flush=True)
        except Exception as e:
            print(f"[VISION] หน้า {page_no} ครั้งที่ {attempt}: {type(e).__name__}", flush=True)
    return ""


async def read_pdf_pages(raw: bytes, max_pages: Optional[int] = None) -> PdfPages:
    """อ่าน PDF ทั้งไฟล์เป็นข้อความรายหน้า

    max_pages: ถ้าไฟล์ยาวเกินนี้ หยุดทันที (ก่อนเรียก AI) ด้วย too_many_pages
    """
    try:
        import fitz  # PyMuPDF
    except Exception:
        raise PdfReadError("pdf_lib_missing", "กรุณาติดตั้ง PyMuPDF: pip install PyMuPDF")

    # เปิดไม่ได้ = ไฟล์เสีย หรือไม่ใช่ PDF จริง
    try:
        doc = fitz.open(stream=raw, filetype="pdf")
    except Exception:
        raise PdfReadError("pdf_unreadable", "ไม่สามารถเปิดไฟล์ PDF ได้")

    try:
        if max_pages is not None and doc.page_count > max_pages:
            raise PdfReadError("too_many_pages", f"ไฟล์ยาว {doc.page_count} หน้า เกิน {max_pages} หน้า")

        # รอบที่ 1 — วนทุกหน้า: เก็บข้อความปกติ + จดว่าหน้าไหนต้องใช้ vision
        page_texts: List[str] = []
        vision_jobs: List[tuple] = []  # (ตำแหน่งหน้า เริ่ม 0, รูปหน้านั้น base64)
        try:
            t_scan = time.perf_counter()
            for i in range(doc.page_count):
                page = doc.load_page(i)
                page_texts.append(page.get_text() or "")  # type: ignore
                if _page_has_large_image(page):
                    vision_jobs.append((i, _render_page_png_b64(page)))
            print(f"[TIME] {'pdf: scan+render':<22} {time.perf_counter() - t_scan:7.2f}s "
                  f"| {doc.page_count} หน้า, ส่ง vision {len(vision_jobs)} หน้า", flush=True)
        except Exception:
            raise PdfReadError("pdf_unreadable", "ไม่สามารถอ่านเนื้อหาในไฟล์ได้")
        page_count = doc.page_count
    finally:
        doc.close()

    # รอบที่ 2 — ยิง vision หลายหน้าพร้อมกัน จำกัดจำนวนพร้อมกันด้วย semaphore
    failed: List[int] = []
    if vision_jobs:
        n_parallel = min(len(vision_jobs), VISION_CONCURRENCY)
        sem = asyncio.Semaphore(n_parallel)

        async def run_one(idx: int, b64: str):
            async with sem:
                # ฟังก์ชันเรียก OpenAI รอจนได้คำตอบ เลยแยกไปทำในเธรดอื่น
                desc = await asyncio.to_thread(describe_page_with_vision, b64, idx + 1)
                return idx, desc

        with timed("pdf: vision", f"{len(vision_jobs)} หน้า / พร้อมกัน {n_parallel}"):
            results = await asyncio.gather(*(run_one(i, b64) for i, b64 in vision_jobs))

        # เอาผล vision ไปแทนข้อความปกติของหน้านั้น · พังทั้ง 2 ครั้ง = ใช้ข้อความปกติ และจดเลขหน้า
        for idx, desc in results:
            if desc:
                page_texts[idx] = desc
            else:
                failed.append(idx + 1)

    return PdfPages(
        page_texts=page_texts,
        page_count=page_count,
        vision_pages=[i + 1 for i, _ in vision_jobs],
        vision_failed_pages=sorted(failed),
    )


def join_labeled_pages(page_texts: List[str]) -> str:
    """ติดป้าย [หน้า N] ทุกหน้า ทิ้งหน้าว่าง ต่อกันด้วยบรรทัดว่าง แล้วทำความสะอาด (รูปแบบเดิมของ /pdf/extract)"""
    labeled = [f"[หน้า {i + 1}]\n{t}" for i, t in enumerate(page_texts) if t.strip()]
    return clean_text("\n\n".join(labeled))
