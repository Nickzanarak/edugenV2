import os
import re
import pathlib
from io import BytesIO
from urllib.parse import quote
from fastapi import APIRouter, HTTPException, Body, Depends
from fastapi.responses import StreamingResponse
from typing import List, Dict, Any
from app.shared.security import get_current_user
from app.bank.bank_service import _read_list
from app.bank.models import ExportOpts
from app.bank import sets_service as sets

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
except ImportError:
    A4 = None

router = APIRouter()

# Issue 2: Use __file__-based path instead of os.getcwd() — reliable on Azure App Service
# app/bank/export.py → ย้อนขึ้น 3 ชั้น (bank → app → โฟลเดอร์โปรเจกต์) เพื่อหาโฟลเดอร์ fonts/
_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent

def _load_th_font():
    font_dir = _PROJECT_ROOT / "fonts"
    f1 = font_dir / "THSarabunNew.ttf"
    try:
        if f1.exists():
            pdfmetrics.registerFont(TTFont("THSarabunNew", str(f1)))
            return "THSarabunNew"
        else:
            print("❌ ไม่พบฟอนต์:", f1)
    except Exception as e:
        print("Font load error:", e)
    return "Helvetica"

def _render_pdf_quiz(title: str, questions: List[Dict[str, Any]], opts: ExportOpts) -> bytes:
    if A4 is None:
        raise HTTPException(500, "reportlab ยังไม่ได้ติดตั้ง (pip install reportlab)")
    buf = BytesIO()
    font_name = _load_th_font()
    style_normal = ParagraphStyle("Normal", fontName=font_name, fontSize=16, leading=20)
    style_title = ParagraphStyle("Title", fontName=font_name, fontSize=18, leading=22, spaceAfter=8)
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    story = [Paragraph(title or "แบบทดสอบ", style_title), Spacer(1, 6)]
    def _mcq_lines(ch: List[str]):
        """ใส่ตัวอักษรกำกับหน้าตัวเลือก (ก. ข. ค. ...)

        ถ้าตัวเลือกมีตัวอักษรกำกับมาแล้ว (เช่น "ก) ..." หรือ "ก. ...") จะตัดของเดิมทิ้ง
        แล้วใส่ใหม่ตามลำดับจริง เพื่อให้เรียงถูกเสมอ

        หมายเหตุ: ต้องเช็คตัวคั่น ) หรือ . ด้วย ไม่ใช่เช็คแค่ตัวอักษรตัวแรก
        เพราะคำไทยจำนวนมากขึ้นต้นด้วย ก ข ค ง จ ฉ (เช่น "การ", "ความ", "งาน", "จำนวน")
        ซึ่งจะทำให้ระบบเข้าใจผิดว่ามีตัวอักษรกำกับอยู่แล้ว
        """
        labels = ["ก", "ข", "ค", "ง", "จ", "ฉ"]
        items = [c for c in (ch or []) if str(c).strip()][:6]

        # รูปแบบตัวอักษรกำกับที่ยอมรับ: "ก) ", "ก.", "ก ) " ฯลฯ
        label_prefix = re.compile(r"^[" + "".join(labels) + r"]\s*[).]\s*")

        out = []
        for i, t in enumerate(items):
            cleaned = label_prefix.sub("", (t or "").strip())
            out.append(f"{labels[i]}. {cleaned}")
        return out
    
    for idx, q in enumerate(questions, start=1):
        qtext = str(q.get("question", "")).strip()
        qtype = (q.get("type", "mcq") or "").lower()
        story.append(Paragraph(f"{idx}) {qtext}", style_normal))
        if qtype == "tf":
            chs = ["ก. จริง", "ข. เท็จ"]
        else:
            ch_raw = q.get("choices") or []
            chs = _mcq_lines(ch_raw)
        for line in chs:
            story.append(Paragraph(f"&nbsp;&nbsp;&nbsp;{line}", style_normal))
        story.append(Spacer(1, 6))

    # เฉลยแยกไว้หน้าสุดท้าย ไม่แทรกใต้แต่ละข้อ
    # เพื่อให้ครูตัดหน้าเฉลยทิ้งแล้วนำข้อสอบไปแจกได้ทันที
    if opts.showAnswers and questions:
        story.append(PageBreak())
        story.append(Paragraph("เฉลย", style_title))
        story.append(Spacer(1, 6))
        for idx, q in enumerate(questions, start=1):
            qtype = (q.get("type", "mcq") or "").lower()
            ans = str(q.get("answer", "")).strip()
            if qtype == "tf":
                # ข้อถูก/ผิดแสดงเป็นคำ อ่านเข้าใจกว่าตัวอักษร ก/ข
                ans = "จริง" if ans.lower() in ["true", "จริง"] else "เท็จ"
            story.append(Paragraph(f"{idx}. {ans}", style_normal))
        
    def _on_page(canvas, doc):
        # ใช้ฟอนต์ที่โหลดไว้แล้วตอนต้น ไม่ต้องลงทะเบียนซ้ำทุกหน้า
        canvas.setFont(font_name, 12 if font_name != "Helvetica" else 10)
        canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, f"หน้า {doc.page}")
        
    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    buf.seek(0)
    return buf.read()

@router.post("/quizzes/{quiz_id}")
def export_quiz_pdf(quiz_id: int, opts: ExportOpts = Body(...), uid: str = Depends(get_current_user)):
    quizzes = _read_list(uid, "quizzes")
    questions = _read_list(uid, "questions")
    qz = next((x for x in quizzes if int(x.get("id", -1)) == quiz_id), None)
    if not qz:
        raise HTTPException(404, "Quiz not found")
    by_id = {int(q["id"]): q for q in questions if "id" in q}
    bundle = [by_id[i] for i in qz.get("question_ids", []) if i in by_id]
    # ชุดที่ไม่มีข้อสอบจะได้ไฟล์เปล่า ผู้ใช้จะงงว่าดาวน์โหลดมาแล้วไม่มีอะไร
    # จึงแจ้งกลับไปให้ชัดตั้งแต่ต้น
    if not bundle:
        raise HTTPException(400, "ชุดนี้ยังไม่มีข้อสอบ")
    return _pdf_response(qz.get("title", "แบบทดสอบ"), (qz.get("title", "quiz") or "quiz"), bundle, opts)


def _pdf_response(title: str, raw_name: str, bundle: List[Dict[str, Any]], opts: ExportOpts):
    """สร้าง PDF + ชื่อไฟล์ (ใช้ร่วมทางเดิม /export/quizzes และทางใหม่ /export/sets · รอบ ฉ แยกออกมา ผลเดิม)"""
    pdf_bytes = _render_pdf_quiz(title, bundle, opts)
    raw_name = raw_name.strip()
    base_no_pdf = re.sub(r"\.pdf$", "", raw_name, flags=re.IGNORECASE)
    # แยกชื่อไฟล์ให้ชัด ครูมักดาวน์โหลดทั้งสองแบบ ถ้าชื่อซ้ำจะทับกันในเครื่อง
    if opts.showAnswers:
        base_no_pdf = f"{base_no_pdf} (เฉลย)"
    fallback = re.sub(r"[^A-Za-z0-9_.-]+", "_", base_no_pdf) or "quiz"
    fallback = f"{fallback}.pdf"
    utf8_name = quote(f"{base_no_pdf}.pdf".encode("utf-8"))
    content_disp = f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{utf8_name}'
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": content_disp},
    )


@router.post("/sets/{setId}")
def export_set_pdf(setId: str, opts: ExportOpts = Body(...), uid: str = Depends(get_current_user)):
    """ส่งออกชุดในคลังแบบใหม่ (รอบ ฉ · 02 B6) · ชื่อไฟล์ไทยอยู่ใน filename*= (หน้าเว็บต้องอ่านตัวนี้ก่อน = บั๊ก 1)"""
    try:
        title, bundle = sets.export_bundle(uid, setId)
    except sets.BankError as e:
        raise HTTPException(e.status, {"code": e.code, "message": e.message})
    return _pdf_response(title, title, bundle, opts)
