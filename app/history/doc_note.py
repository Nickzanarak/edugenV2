"""โน้ตแบบใหม่ผูกกับเอกสาร (รอบ ฉ · 01 §6.7 · 02 N1)

users/{uid}/documents/{docId}/slots/note = {content, updatedAt}

- โน้ตอยู่ใต้เอกสาร ลบเอกสาร = โน้ตหายด้วย (แก้บั๊ก 3 ของทางเดิม /notes ที่โน้ตค้าง)
- กุญแจคือ docId ไม่ใช่ชื่อไฟล์ (แก้บั๊ก 6: ไฟล์ชื่อซ้ำ / ข้อความพิมพ์เองใช้โน้ตร่วมกัน)
- เขียนโน้ตไม่ขยับ updatedAt ของปก (ลำดับในรายการไม่เปลี่ยน · 01 §7) แค่ draft → active
- ทางเดิม /notes/{file_id} (history/notes.py) ไม่แตะ
"""
from typing import Dict

from app.db import documents as docs_db
from app.jobs import job_service

NOTE_MAX_CHARS = 200_000   # 01 §9 ข้อ 10


class NoteError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _db():
    try:
        return docs_db._get_db()
    except docs_db.DbUnavailable:
        raise NoteError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)


def _refs(db, uid: str, doc_id: str):
    cover_ref = docs_db._doc_ref(db, uid, doc_id)
    return cover_ref, cover_ref.collection("slots").document("note")


def _out(data) -> Dict:
    data = data or {}
    return {"content": data.get("content") or "", "updatedAt": data.get("updatedAt")}


def get_note(uid: str, doc_id: str) -> Dict:
    """ยังไม่เคยเขียน = โน้ตว่าง (กฎ 19) · อ่านพัง = error ไม่ใช่โน้ตว่าง (กฎ 20)"""
    db = _db()
    cover_ref, note_ref = _refs(db, uid, doc_id)
    try:
        if not cover_ref.get().exists:
            raise NoteError("not_found", "ไม่พบเอกสาร", 404)
        snap = note_ref.get()
    except NoteError:
        raise
    except Exception as e:
        print(f"[NOTE] อ่านโน้ตไม่สำเร็จ {doc_id}: {type(e).__name__}: {e}", flush=True)
        raise NoteError("load_failed", "โหลดโน้ตไม่สำเร็จ", 500)
    return _out(snap.to_dict() if snap.exists else None)


def save_note(uid: str, doc_id: str, content) -> Dict:
    """เขียนทับทั้งโน้ต (หน้าเว็บบันทึกเองเมื่อหยุดพิมพ์) · เก็บตามที่พิมพ์ ไม่ตัดช่องว่าง
    โน้ต + ป้ายบนปก (hasNote, status) เขียนใน transaction เดียว"""
    if not isinstance(content, str):
        raise NoteError("bad_request", "ต้องมีช่อง content เป็นข้อความ", 400)
    if len(content) > NOTE_MAX_CHARS:
        raise NoteError("note_too_long", f"โน้ตยาวเกิน {NOTE_MAX_CHARS:,} ตัวอักษร", 413)
    db = _db()
    cover_ref, note_ref = _refs(db, uid, doc_id)

    def body(tx):
        cover = cover_ref.get(transaction=tx)
        if not cover.exists:
            raise NoteError("not_found", "ไม่พบเอกสาร", 404)
        tx.set(note_ref, {"content": content, "updatedAt": docs_db._now()})
        patch = {"hasNote": bool(content.strip())}
        if (cover.to_dict() or {}).get("status") == "draft":
            patch["status"] = "active"
        tx.update(cover_ref, patch)

    try:
        job_service._in_transaction(db, body)
        snap = note_ref.get()
    except NoteError:
        raise
    except Exception as e:
        print(f"[NOTE] บันทึกโน้ตไม่สำเร็จ {doc_id}: {type(e).__name__}: {e}", flush=True)
        raise NoteError("save_failed", "บันทึกโน้ตไม่สำเร็จ", 500)
    return _out(snap.to_dict())
