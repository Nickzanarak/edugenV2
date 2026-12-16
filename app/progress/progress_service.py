"""ความก้าวหน้า — หน้า /progress (05-plan07 ข้อ 6.2)

อ่านแค่ปกแฟ้มทุกเล่มแบบเบา (select) ไม่เปิดช่องข้อสอบของเล่มไหนเลย แล้วคิดตัวเลข + เรียงลำดับที่นี่
- นับเฉพาะเล่มที่ส่งข้อสอบแล้ว (quizStats.submitCount > 0)
- ควรทบทวน = เล่มที่ reviewPending > 0 · ค้างมากก่อน ถ้าเท่ากัน ใช้ล่าสุดก่อน
- ▲▼ เทียบ % ของรอบ "ทำทั้งชุด" ล่าสุด (lastFull) กับรอบก่อนหน้า (prevFull) เท่านั้น
- ปกเก่าที่ไม่มีช่องใหม่ ใช้ค่าเริ่มต้น 0 / None
"""
import datetime
from typing import Dict, List, Optional, Tuple

from app.db import documents as docs_db

COVER_FIELDS = ["fileName", "sourceType", "quizStats", "reviewPending", "updatedAt"]

_OLDEST = datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


class ProgressError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _trend(stats: Dict) -> Optional[str]:
    """"up" / "down" · เท่ากัน หรือรอบทำทั้งชุดยังไม่ถึง 2 ครั้ง หรือไม่มีข้อ = None"""
    last, prev = stats.get("lastFull"), stats.get("prevFull")
    if not last or not prev:
        return None
    last_total, prev_total = last.get("total") or 0, prev.get("total") or 0
    if last_total <= 0 or prev_total <= 0:
        return None
    # เทียบ % แบบคูณไขว้ ไม่ต้องหาร (80% กับ 80% ต้องเท่ากันพอดี)
    now, before = (last.get("score") or 0) * prev_total, (prev.get("score") or 0) * last_total
    if now > before:
        return "up"
    if now < before:
        return "down"
    return None


def _when(row: Dict) -> datetime.datetime:
    return row.get("updatedAt") or _OLDEST


def summarize(covers: List[Tuple[str, Dict]]) -> Dict:
    """ตัวเลขทั้งหน้า จากรายการ (docId, ปกแฟ้ม) · ฟังก์ชันล้วน ไม่แตะฐานข้อมูล"""
    books: List[Dict] = []
    need: List[Dict] = []
    for doc_id, cover in covers:
        stats = cover.get("quizStats") or {}
        if (stats.get("submitCount") or 0) <= 0:
            continue
        pending = cover.get("reviewPending") or 0
        books.append({
            "docId": doc_id,
            "fileName": cover.get("fileName") or "",
            "sourceType": cover.get("sourceType") or "",
            "lastScore": stats.get("lastScore"),
            "lastTotal": stats.get("lastTotal"),
            "submitCount": stats.get("submitCount") or 0,
            "trend": _trend(stats),
            "updatedAt": cover.get("updatedAt"),
        })
        if pending > 0:
            need.append({
                "docId": doc_id,
                "fileName": cover.get("fileName") or "",
                "lastScore": stats.get("lastScore"),
                "lastTotal": stats.get("lastTotal"),
                "pending": pending,
                "updatedAt": cover.get("updatedAt"),
            })
    books.sort(key=_when, reverse=True)
    need.sort(key=_when, reverse=True)
    need.sort(key=lambda r: r["pending"], reverse=True)      # sort คงลำดับเดิมเมื่อเท่ากัน → ใหม่ก่อน
    return {
        "totals": {
            "books": len(books),
            "score": sum(b["lastScore"] or 0 for b in books),
            "total": sum(b["lastTotal"] or 0 for b in books),
            "pending": sum(r["pending"] for r in need),
        },
        "needReview": need,
        "books": books,
    }


def get_progress(uid: str) -> Dict:
    try:
        covers = docs_db.stream_covers(uid, COVER_FIELDS)
    except docs_db.DbUnavailable:
        raise ProgressError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)
    return summarize(covers)
