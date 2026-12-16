"""ชั้น DB แบบใหม่ของเอกสาร (รอบ ข · ตาม docs/redesign/01-db-design.md §6.1–6.4)

users/{uid}/documents/{docId}              ปกแฟ้ม
users/{uid}/documents/{docId}/parts/0000   เนื้อหาเต็มเป็นท่อน (ท่อนละ ≤ 700,000 ไบต์)
users/{uid}/documents/{docId}/chunks/001   กล่องก้อน (เนื้อหา > 700,000 ไบต์ บีบอัด zlib)

ของเดิม (histories, notes, bank) ไม่แตะ
"""
import hashlib
import zlib
from typing import Dict, List, Optional, Tuple

from app.db import firebase

SCHEMA_VERSION = 1
PART_MAX_BYTES = 700_000       # ท่อนเนื้อหาเต็ม
BOX_TEXT_MAX_BYTES = 700_000   # เนื้อหาก้อนเกินนี้บีบอัด
BATCH_BUDGET_BYTES = 8_000_000  # Firestore รับ 10 MiB ต่อ batch · เผื่อไว้ราว 2 MB
BATCH_MAX_OPS = 400             # Firestore รับ 500 คำสั่งต่อ batch · เผื่อไว้


class DbUnavailable(Exception):
    """ยังไม่ได้ต่อ Firestore"""


class DocumentCorrupt(Exception):
    """ข้อมูลที่อ่านกลับไม่ตรงกับตอนบันทึก (ท่อนหาย กล่องหาย หรือ md5 ไม่ตรง) · ไม่แบ่งใหม่เงียบ ๆ"""


# ---------------------------------------------------------------- ตัวช่วย

def _get_db():
    db = firebase.get_firestore_db()
    if db is None:
        raise DbUnavailable("Firestore ยังไม่พร้อม")
    return db


def _now():
    """เวลาจากเซิร์ฟเวอร์ Firestore (ในเทสต์ที่ไม่มีไลบรารี ใช้เวลาเครื่อง)"""
    if firebase.firestore is not None:
        return firebase.firestore.SERVER_TIMESTAMP
    import datetime
    return datetime.datetime.now(datetime.timezone.utc)


def text_hash(text: str) -> str:
    """ลายนิ้วมือ md5 แบบเดียวกับ chunking._cache_key"""
    return hashlib.md5(text.encode("utf-8", errors="ignore")).hexdigest()


def split_parts(text: str, max_bytes: int = PART_MAX_BYTES) -> List[str]:
    """ตัดเนื้อหาเต็มเป็นท่อน ท่อนละไม่เกิน max_bytes (UTF-8) ตัดที่ขอบตัวอักษร (ตัดกลางหน้าได้)"""
    data = text.encode("utf-8")
    parts: List[str] = []
    pos = 0
    while pos < len(data):
        end = min(pos + max_bytes, len(data))
        # ถอยจนไม่ตัดกลางตัวอักษร (ไบต์ต่อเนื่องของ UTF-8 ขึ้นต้นด้วย 10xxxxxx)
        while end < len(data) and (data[end] & 0xC0) == 0x80:
            end -= 1
        parts.append(data[pos:end].decode("utf-8"))
        pos = end
    return parts or [""]


def pack_chunk_text(text: str, max_bytes: int = BOX_TEXT_MAX_BYTES) -> Dict:
    """เนื้อหาก้อน → ช่อง text / textZip / compressed"""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return {"text": text, "textZip": None, "compressed": False}
    return {"text": None, "textZip": zlib.compress(raw, 6), "compressed": True}


def unpack_chunk_text(box: Dict) -> str:
    """อ่านเนื้อหาก้อนกลับ (คลายถ้าบีบอัด) แล้วเช็ก md5 กับ chunkHash"""
    if box.get("compressed"):
        try:
            text = zlib.decompress(bytes(box["textZip"])).decode("utf-8")
        except Exception as e:
            raise DocumentCorrupt(f"ก้อน {box.get('no')}: คลายบีบอัดไม่ได้ ({type(e).__name__})")
    else:
        text = box.get("text")
        if text is None:
            raise DocumentCorrupt(f"ก้อน {box.get('no')}: ไม่มีเนื้อหา")
    want = box.get("chunkHash")
    if want and text_hash(text) != want:
        raise DocumentCorrupt(f"ก้อน {box.get('no')}: md5 ไม่ตรง")
    return text


def _doc_ref(db, uid: str, doc_id: Optional[str] = None):
    return db.collection("users").document(uid).collection("documents").document(doc_id)


def _size(value) -> int:
    """ขนาดโดยประมาณ ใช้แบ่ง batch (นับแค่เนื้อหาใหญ่ ๆ พอ)"""
    if isinstance(value, str):
        return len(value.encode("utf-8")) + 1
    if isinstance(value, (bytes, bytearray)):
        return len(value)
    if isinstance(value, dict):
        return sum(len(k) + 1 + _size(v) for k, v in value.items()) + 32
    if isinstance(value, (list, tuple)):
        return sum(_size(v) for v in value) + 8
    return 8


# ---------------------------------------------------------------- เขียน

def build_records(*, file_name: str, source_type: str, text: str, plan,
                  vision_failed_pages: Optional[List[int]] = None) -> Dict:
    """สร้างข้อมูลที่จะเขียนทั้งหมด (ยังไม่เขียน) · plan = ChunkPlan จาก topic_chunker"""
    h = text_hash(text)
    now = _now()
    parts = split_parts(text)
    groups = [{"start": s, "end": e} for s, e in plan.groups]
    chunks = []
    for c in plan.chunks:
        chunks.append({
            "no": c.no,
            "start": c.start,
            "end": c.end,
            "chars": len(c.text),
            "groups": [{"start": s, "end": e} for s, e in c.groups],
            **pack_chunk_text(c.text),
            "chunkHash": text_hash(c.text),
            "textHash": h,
            "chunkingVersion": plan.version,
            "summary": None,
            "createdAt": now,
            "summarizedAt": None,
            "topics": None,
        })
    cover = {
        "fileName": file_name,
        "sourceType": source_type,
        "status": "draft",
        "pageCount": plan.page_count,
        "charCount": len(text),
        "partCount": len(parts),
        "textHash": h,
        "chunking": {
            "version": plan.version,
            "textHash": h,
            "method": plan.method,
            "aiRaw": plan.ai_raw,
            "groups": groups,
            "chunkCount": len(chunks),
            "createdAt": now,
        },
        "topicCount": len(groups),
        "summaryState": "none",
        "visionFailedPages": list(vision_failed_pages or []),
        "quizStats": {"questionCount": 0, "submitCount": 0, "lastScore": None, "lastTotal": None,
                      "lastFull": None, "prevFull": None},
        "reviewPending": 0,       # ช่วงที่พลาดและยังทบทวนไม่เสร็จ (05-plan07 ข้อ 7.3) · ไม่อยู่ใน quizStats
        "createdAt": now,
        "updatedAt": now,
        "schemaVersion": SCHEMA_VERSION,
        "migratedFrom": None,
    }
    return {
        "cover": cover,
        "parts": [{"no": i, "text": t} for i, t in enumerate(parts)],
        "chunks": chunks,
    }


def create_document(uid: str, records: Dict, db=None) -> str:
    """เขียนท่อน + กล่องก้อนทุกกล่อง + ปกแฟ้ม แล้วคืน docId

    ปกติจบใน batch เดียว (ทั้งหมดสำเร็จหรือพังพร้อมกัน)
    ถ้าใหญ่เกินงบ batch แบ่งเป็นหลาย batch โดยปกแฟ้มอยู่ batch สุดท้าย
    (ไม่มีปก = หน้าเว็บมองไม่เห็นเอกสาร) · พังกลางทาง ลบที่เขียนไปแล้วทิ้ง
    """
    db = db or _get_db()
    ref = _doc_ref(db, uid)

    writes = [(ref.collection("parts").document(f"{p['no']:04d}"), p) for p in records["parts"]]
    writes += [(ref.collection("chunks").document(f"{c['no']:03d}"), c) for c in records["chunks"]]
    writes.append((ref, records["cover"]))

    # จัดเป็น batch ตามงบขนาดและจำนวนคำสั่ง
    batches: List[list] = [[]]
    used = 0
    for w in writes:
        size = _size(w[1])
        if batches[-1] and (used + size > BATCH_BUDGET_BYTES or len(batches[-1]) >= BATCH_MAX_OPS):
            batches.append([])
            used = 0
        batches[-1].append(w)
        used += size

    done: list = []
    try:
        for group in batches:
            b = db.batch()
            for r, data in group:
                b.set(r, data)
            b.commit()
            done.extend(r for r, _ in group)
    except Exception:
        _cleanup(db, done)
        raise
    if len(batches) > 1:
        print(f"[DB] เขียนเอกสาร {ref.id} แบ่ง {len(batches)} batch", flush=True)
    return ref.id


def _cleanup(db, refs) -> None:
    """ลบแฟ้มที่เขียนไปแล้วตอนพังกลางทาง (พยายามเต็มที่ ไม่ให้ error ซ้อน)"""
    for r in refs:
        try:
            r.delete()
        except Exception:
            pass


# ---------------------------------------------------------------- อ่าน

def get_cover(uid: str, doc_id: str, db=None) -> Optional[Dict]:
    db = db or _get_db()
    snap = _doc_ref(db, uid, doc_id).get()
    return snap.to_dict() if snap.exists else None


def read_full_text(uid: str, doc_id: str, cover: Optional[Dict] = None, db=None) -> str:
    """ต่อท่อนกลับเป็นเนื้อหาเต็ม (อ่านแค่ partCount ท่อน) แล้วเช็ก md5 กับ textHash"""
    db = db or _get_db()
    cover = cover or get_cover(uid, doc_id, db=db)
    if cover is None:
        raise KeyError(doc_id)
    parts_ref = _doc_ref(db, uid, doc_id).collection("parts")
    texts = []
    for i in range(cover["partCount"]):
        snap = parts_ref.document(f"{i:04d}").get()
        if not snap.exists:
            raise DocumentCorrupt(f"ท่อน {i:04d} หาย")
        texts.append(snap.to_dict()["text"])
    text = "".join(texts)
    if text_hash(text) != cover["textHash"]:
        raise DocumentCorrupt("เนื้อหาเต็มที่ต่อกลับ md5 ไม่ตรงกับปกแฟ้ม")
    return text


def save_chunk_summary(uid: str, doc_id: str, no: int, summary: Dict, db=None) -> None:
    """เก็บผลสรุปรายก้อน (Map) ลงกล่อง (รอบ ค) · ไม่แตะเนื้อหาก้อน"""
    db = db or _get_db()
    box = _doc_ref(db, uid, doc_id).collection("chunks").document(f"{no:03d}")
    box.update({"summary": summary, "summarizedAt": _now()})


def save_chunk_topics(uid: str, doc_id: str, no: int, topics: Dict, db=None) -> None:
    """เก็บหัวข้อคำใบ้ข้อสอบของก้อน {items, used, createdAt} ลงกล่อง (รอบ ง) · ไม่แตะเนื้อหาก้อน"""
    db = db or _get_db()
    box = _doc_ref(db, uid, doc_id).collection("chunks").document(f"{no:03d}")
    box.update({"topics": topics})


# ---------------------------------------------------------------- รายการ / ลบ (รอบ ฉ)

# ช่องเบาของรายการเอกสาร (01 §7 "ช่องเบาของแถบประวัติ" + ที่ 02 D2 ขอเพิ่ม)
LIST_FIELDS = ["fileName", "sourceType", "status", "pageCount", "topicCount", "summaryState",
               "quizStats", "qaCount", "hasNote", "createdAt", "updatedAt"]


class BadCursor(Exception):
    """cursor ชี้เอกสารที่ไม่มีแล้ว (เช่น ถูกลบระหว่างกดดูเพิ่ม)"""


def list_covers(uid: str, limit: int, cursor: Optional[str] = None, db=None):
    """ปกแฟ้มทีละหน้า เรียง updatedAt ใหม่ → เก่า อ่านแค่ช่องเบา (select)

    คืน (รายการ [(docId, dict)], nextCursor) · nextCursor = docId ของตัวสุดท้าย ถ้ายังมีต่อ ไม่งั้น None
    อ่านพัง = โยน error ต่อ (ห้ามคืนรายการว่าง · กฎ 20 / บั๊ก 4)
    """
    db = db or _get_db()
    coll = db.collection("users").document(uid).collection("documents")
    query = coll.select(LIST_FIELDS).order_by("updatedAt", direction="DESCENDING")
    if cursor:
        snap = _doc_ref(db, uid, cursor).get()
        if not snap.exists:
            raise BadCursor(cursor)
        query = query.start_after(snap)
    snaps = list(query.limit(limit + 1).stream())   # อ่านเกิน 1 ไว้รู้ว่ายังมีต่อไหม
    items = [(s.id, s.to_dict()) for s in snaps[:limit]]
    next_cursor = items[-1][0] if len(snaps) > limit and items else None
    return items, next_cursor


def stream_covers(uid: str, fields: List[str], db=None) -> List[Tuple[str, Dict]]:
    """ปกแฟ้มทุกเล่มของผู้ใช้ อ่านแค่ช่องที่ขอ (select) ไม่แบ่งหน้า · หน้าความก้าวหน้า (05-plan07 ข้อ 6.2)

    อ่านพัง = โยน error ต่อ (ห้ามคืนรายการว่าง · กฎ 20)
    """
    db = db or _get_db()
    coll = db.collection("users").document(uid).collection("documents")
    return [(s.id, s.to_dict() or {}) for s in coll.select(fields).stream()]


def delete_document(uid: str, doc_id: str, db=None) -> int:
    """ลบปกแฟ้ม + ทุกอย่างข้างใต้ (parts chunks slots/* qa) ด้วย recursive_delete (กฎ 7)
    ข้อที่เก็บลงคลังอยู่ที่ bankSets ไม่ได้อยู่ใต้เอกสาร จึงไม่หาย · คืนจำนวนแฟ้มที่ลบ"""
    db = db or _get_db()
    return db.recursive_delete(_doc_ref(db, uid, doc_id))


def read_chunks(uid: str, doc_id: str, cover: Optional[Dict] = None, db=None) -> List[Dict]:
    """อ่านกล่องก้อนทุกกล่อง (แค่ chunkCount กล่อง) คืน dict ที่มี text เป็นข้อความปกติเสมอ"""
    db = db or _get_db()
    cover = cover or get_cover(uid, doc_id, db=db)
    if cover is None:
        raise KeyError(doc_id)
    chunks_ref = _doc_ref(db, uid, doc_id).collection("chunks")
    return [_load_chunk(chunks_ref, no, cover) for no in range(1, cover["chunking"]["chunkCount"] + 1)]


def read_chunk(uid: str, doc_id: str, no: int, cover: Optional[Dict] = None, db=None) -> Dict:
    """อ่านกล่องก้อนกล่องเดียว (ข้อทบทวน 05-plan07 ข้อ 5.3) · เช็กแบบเดียวกับ read_chunks"""
    db = db or _get_db()
    cover = cover or get_cover(uid, doc_id, db=db)
    if cover is None:
        raise KeyError(doc_id)
    return _load_chunk(_doc_ref(db, uid, doc_id).collection("chunks"), no, cover)


def _load_chunk(chunks_ref, no: int, cover: Dict) -> Dict:
    """กล่องก้อน 1 กล่อง: ต้องมีอยู่ + textHash ตรงกับปก · text เป็นข้อความปกติเสมอ (คลายบีบอัดแล้ว)"""
    snap = chunks_ref.document(f"{no:03d}").get()
    if not snap.exists:
        raise DocumentCorrupt(f"กล่องก้อน {no:03d} หาย")
    box = snap.to_dict()
    if box.get("textHash") != cover["textHash"]:
        raise DocumentCorrupt(f"กล่องก้อน {no:03d} ไม่ใช่ของเอกสารนี้ (textHash ไม่ตรง)")
    box["text"] = unpack_chunk_text(box)
    box.pop("textZip", None)
    return box


LIGHT_CHUNK_FIELDS = ["no", "start", "end", "topics"]


def read_chunks_light(uid: str, doc_id: str, db=None) -> List[Dict]:
    """กล่องก้อนแบบเบา {no, start, end, topics} ไว้ตั้งชื่อช่วง · ไม่อ่านเนื้อหา (กล่องหนึ่งใหญ่ได้เกือบ 1 MB)"""
    db = db or _get_db()
    chunks_ref = _doc_ref(db, uid, doc_id).collection("chunks")
    return [s.to_dict() for s in chunks_ref.select(LIGHT_CHUNK_FIELDS).stream()]
