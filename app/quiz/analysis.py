"""ผลวิเคราะห์จุดอ่อนของข้อสอบหลัก (05-plan07-design ข้อ 4) · ฟังก์ชันล้วน ไม่แตะ DB

- แต่ละช่วง (= ก้อน) มี 2 สถานะ: พลาด (ผิด ≥ 1 ข้อ) / ทำได้ดี (ถูกหมด)
- ใช้การส่งครั้งล่าสุด: answers ของการส่งแต่ละครั้งมีคำตอบของทุกข้อที่มีตอนนั้น และระบบไม่ลบข้อ
- ข้อประยุกต์นับเข้าช่วงของมันเอง (sourceChunk รับมาจากข้อต้นแบบแล้ว)
- เรียง: พลาดก่อน ผิดมาก → น้อย (เท่ากันตามเลขก้อน) แล้วต่อด้วยทำได้ดีตามเลขก้อน
"""
from typing import Dict, List, Optional, Tuple

from app.quiz.generator import page_label

TOPICS_SHOWN = 3


def range_label(box: Dict, source_type: str) -> str:
    """PDF = "หน้า 12-18" · ข้อความพิมพ์เอง (เลขหน้าเป็นของจำลอง) = "ส่วนที่ 3" """
    return page_label(box, {"sourceType": source_type}) or f"ส่วนที่ {box['no']}"


def range_topics(box: Dict) -> Tuple[List[str], bool]:
    """หัวข้อคำใบ้ 3 ตัวแรก + มีมากกว่านั้นไหม · ก้อนที่ยังไม่มีหัวข้อ = ([], False)"""
    items = list((box.get("topics") or {}).get("items") or [])
    return items[:TOPICS_SHOWN], len(items) > TOPICS_SHOWN


def compute(questions: List[Dict], submits: List[Dict], boxes: List[Dict],
            source_type: str) -> Optional[Dict]:
    """ผลวิเคราะห์ของการส่งครั้งล่าสุด · ยังไม่เคยส่ง = None"""
    if not submits:
        return None
    last = submits[-1]
    by_qid = {q.get("qid"): q for q in questions}
    counts: Dict[int, List[int]] = {}           # เลขก้อน → [total, wrong]
    for qid, ans in (last.get("answers") or {}).items():
        q = by_qid.get(qid)
        if q is None or q.get("sourceChunk") is None:
            continue
        c = counts.setdefault(int(q["sourceChunk"]), [0, 0])
        c[0] += 1
        if str(ans or "").lower() != str(q.get("answer") or "").lower():
            c[1] += 1

    by_no = {b.get("no"): b for b in boxes}
    ranges = []
    for chunk, (total, wrong) in counts.items():
        box = by_no.get(chunk) or {"no": chunk}
        topics, more = range_topics(box)
        ranges.append({"chunk": chunk, "label": range_label(box, source_type), "topics": topics,
                       "moreTopics": more, "total": total, "wrong": wrong,
                       "status": "weak" if wrong else "good"})
    ranges.sort(key=lambda r: (r["status"] != "weak", -r["wrong"], r["chunk"]))
    return {"round": last.get("no"), "ranges": ranges,
            "weakCount": sum(1 for r in ranges if r["status"] == "weak")}


def review_pending(analysis: Optional[Dict], review_ranges: Dict[str, Dict]) -> int:
    """ช่วงที่พลาดในผลล่าสุด และยังทบทวนไม่เสร็จ (ยังไม่กด หรือทำค้าง)"""
    if not analysis:
        return 0
    return sum(1 for r in analysis.get("ranges") or []
               if r.get("status") == "weak"
               and (review_ranges.get(str(r.get("chunk"))) or {}).get("status") != "done")
