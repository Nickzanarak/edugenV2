"""สรุปเอกสารแบบใหม่ (รอบ ค · ไฟล์ไอเดีย 02 · 01-db-design §6.4–6.5, กฎ 24–27)

ลำดับ (งานเบื้องหลัง ผ่าน app/jobs):
1. อ่านกล่องก้อน (แบ่งไว้ตั้งแต่อัปโหลด ไม่แบ่งใหม่)
2. ก้อนเดียว: เรียก AI 2 ครั้ง (หัวข้อ แล้วภาพรวม) ส่งเนื้อหาก้อนตรง ๆ
3. หลายก้อน: Map ทุกก้อนพร้อมกัน (ไม่เกิน 15) เก็บผลลงกล่อง → Reduce 1 ครั้ง มีงบความยาว
4. ด่านเรื่องหาย: เรื่องที่ไม่มีหัวข้อช่วงหน้าทับ → หยิบหัวข้อของเรื่องนั้นจากผล Map (ไม่เรียก AI)
5. เขียนผลลง slots/summary + ปกแฟ้ม (summaryState / status / updatedAt) ในครั้งเดียว

พัง (เจ้าของตกลงรอบ ค):
- การเรียก AI แต่ละครั้งลองใหม่ 1 ครั้ง ยังพัง = งานพัง ผู้ใช้กดลองใหม่ได้
- ผล Map ที่สำเร็จเก็บในกล่องแล้ว กดใหม่ทำเฉพาะก้อนที่ยังไม่มีผล + Reduce
- ไม่มีการเอาผลดิบมาต่อกันแทนสรุป (ทางเดิมทำแบบนั้นเงียบ ๆ = A1)

ยืมตัวกรองตัวเลข _clean_data_points จาก summarize_service.py (ทางเดิม /summarize ลบแล้วรอบ 4ค)
"""
import json
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional, Tuple

from app.db import documents as docs_db
from app.db.firebase import log_user_event
from app.jobs import job_service as js
from app.shared import ai_service
from app.shared.config import settings
from app.shared.text import safe_json_loads
from app.summary import doc_prompts as P
from app.summary.summarize_service import SummarizeService

MAP_WORKERS = 15      # เท่าจำนวนก้อนปกติสูงสุด (เดิม 10)
AI_ATTEMPTS = 2       # ครั้งแรก + ลองใหม่ 1 ครั้ง
STATE_FIELD = "summaryState"


class SummaryError(Exception):
    """เริ่ม/อ่านสรุปไม่ได้ · code ให้หน้าเว็บแปลงเป็นข้อความ"""

    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class _AIFailed(Exception):
    pass


# ---------------------------------------------------------------- เรียก AI

def _complete(messages: List[Dict], label: str) -> str:
    """เรียก AI 1 ครั้ง (ไม่ให้ไลบรารีลองซ้ำเอง) แล้วพิมพ์เวลา + โทเคนลง log ไว้วัด"""
    t0 = time.perf_counter()
    r = ai_service.create_once(
        timeout=settings.SUMMARY_AI_TIMEOUT,
        model=settings.AI_MODEL,
        messages=messages,
        temperature=0.15,
        response_format={"type": "json_object"},
    )
    u = getattr(r, "usage", None)
    tokens = f"เข้า {u.prompt_tokens} ออก {u.completion_tokens}" if u else ""
    print(f"[TIME] {label:<22} {time.perf_counter() - t0:7.2f}s | {tokens}", flush=True)
    return r.choices[0].message.content


def _ask_json(messages: List[Dict], label: str, ok: Callable[[Dict], bool]) -> Dict:
    """เรียก AI แล้วแปลง JSON · error หรือคำตอบใช้ไม่ได้ ลองใหม่ 1 ครั้ง · ยังไม่ได้ → _AIFailed"""
    for attempt in range(1, AI_ATTEMPTS + 1):
        try:
            data = safe_json_loads(_complete(messages, label), {})
            if isinstance(data, dict) and ok(data):
                return data
            print(f"[SUM] {label}: คำตอบใช้ไม่ได้ (ครั้งที่ {attempt})", flush=True)
        except Exception as e:
            print(f"[SUM] {label}: {type(e).__name__}: {e} (ครั้งที่ {attempt})", flush=True)
    raise _AIFailed(label)


def _has_sections(d: Dict) -> bool:
    return bool(_clean_sections(d.get("sections"), 1, 1, force_range=True))


def _has_overview(d: Dict) -> bool:
    return bool(SummarizeService._norm_str(d.get("overview") if isinstance(d.get("overview"), str) else ""))


# ---------------------------------------------------------------- ทำความสะอาดผล

def _to_int(x) -> Optional[int]:
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if isinstance(x, str) and x.strip().isdigit():
        return int(x.strip())
    return None


def _fix_pages(start, end, lo: int, hi: int) -> Tuple[Optional[int], Optional[int]]:
    """ช่วงหน้าที่ AI ใส่: ไม่ใช่ตัวเลข = ไม่มีหน้า · กลับด้านสลับให้ · เกินขอบตัดให้อยู่ใน [lo, hi]"""
    s, e = _to_int(start), _to_int(end)
    if s is None and e is None:
        return None, None
    s = e if s is None else s
    e = s if e is None else e
    if s > e:
        s, e = e, s
    if e < lo or s > hi:
        return None, None
    return max(s, lo), min(e, hi)


def _clean_sections(raw, lo: int, hi: int, *, force_range: bool = False,
                    default_range: Optional[Tuple[int, int]] = None) -> List[Dict]:
    """หัวข้อที่มีทั้งชื่อและเนื้อหา + ช่วงหน้า
    force_range: ข้อความพิมพ์เอง (AI ไม่เห็นเลขหน้า) ใช้ช่วงของก้อนเลย
    default_range: ก้อนที่มีเรื่องเดียว AI ลืมใส่หน้า ใช้ช่วงของก้อน (ไม่กำกวม)
    """
    out: List[Dict] = []
    for s in raw if isinstance(raw, list) else []:
        if not isinstance(s, dict):
            continue
        title = s.get("title") if isinstance(s.get("title"), str) else ""
        summary = s.get("summary") if isinstance(s.get("summary"), str) else ""
        title, summary = title.strip(), summary.strip()
        if not title or not summary:
            continue
        if force_range:
            start, end = lo, hi
        else:
            start, end = _fix_pages(s.get("start"), s.get("end"), lo, hi)
            if start is None and default_range:
                start, end = default_range
        out.append({"title": title, "summary": summary, "start": start, "end": end})
    return out


def _clean_keys(raw) -> List[str]:
    return [k.strip() for k in (raw if isinstance(raw, list) else []) if isinstance(k, str) and k.strip()]


def _unique_dps(dps: List[Dict]) -> List[Dict]:
    seen, out = set(), []
    for d in dps:
        k = (d.get("label", ""), d.get("value", ""))
        if k not in seen:
            seen.add(k)
            out.append(d)
    return out


# ---------------------------------------------------------------- Map

def _box_ranges(box: Dict, source_type: str):
    lo, hi = box["start"], box["end"]
    groups = box.get("groups") or []
    default = (lo, hi) if len(groups) <= 1 else None
    return lo, hi, source_type != "pdf", default


def _map_one(db, uid: str, doc_id: str, box: Dict, source_type: str, total: int) -> Dict:
    label = f"sum: map {box['no']}/{total}"
    data = _ask_json([{"role": "user", "content": P.map_prompt(box["text"])}], label, _has_sections)
    lo, hi, force, default = _box_ranges(box, source_type)
    result = {
        "sections": _clean_sections(data.get("sections"), lo, hi, force_range=force, default_range=default),
        "keyPoints": _clean_keys(data.get("key_points")),
        "dataPoints": SummarizeService._clean_data_points(data.get("data_points")),
    }
    docs_db.save_chunk_summary(uid, doc_id, box["no"], result, db=db)
    return result


def _map_all(db, uid: str, doc_id: str, boxes: List[Dict], source_type: str) -> List[Dict]:
    """Map ก้อนที่ยังไม่มีผล (กดใหม่หลังพัง = ทำเฉพาะก้อนที่ขาด) · มีก้อนพัง = งานพัง หลังเก็บก้อนที่สำเร็จแล้ว"""
    results: List[Optional[Dict]] = [b.get("summary") or None for b in boxes]
    todo = [i for i, r in enumerate(results) if r is None]
    failed: List[int] = []
    if todo:
        with ThreadPoolExecutor(max_workers=min(len(todo), MAP_WORKERS)) as pool:
            futures = {i: pool.submit(_map_one, db, uid, doc_id, boxes[i], source_type, len(boxes))
                       for i in todo}
            for i, f in futures.items():
                try:
                    results[i] = f.result()
                except Exception as e:
                    print(f"[SUM] map ก้อน {boxes[i]['no']} พัง: {type(e).__name__}: {e}", flush=True)
                    failed.append(boxes[i]["no"])
    if failed:
        raise js.JobError("ai_failed", f"สรุปส่วนที่ {', '.join(map(str, failed))} ไม่สำเร็จ "
                                       "กดลองใหม่ได้ (ส่วนที่สรุปแล้วไม่ต้องทำซ้ำ)")
    return results  # type: ignore[return-value]


# ---------------------------------------------------------------- Reduce + ด่านเรื่องหาย

def _overlaps(a: Dict, s: int, e: int) -> bool:
    return a.get("start") is not None and a["start"] <= e and s <= a["end"]


def _fill_missing(sections: List[Dict], topics: List[P.TopicSize], maps: List[Dict]):
    """เรื่องที่ไม่มีหัวข้อไหนช่วงหน้าทับ → เติมหัวข้อของเรื่องนั้นจากผล Map (ไม่มีก็ข้าม)"""
    out = list(sections)
    filled: List[Dict] = []
    used = set()
    for t in topics:
        if any(_overlaps(sec, t.start, t.end) for sec in out):
            continue
        adds = []
        for mi, m in enumerate(maps):
            for si, sec in enumerate(m["sections"]):
                if (mi, si) not in used and _overlaps(sec, t.start, t.end):
                    used.add((mi, si))
                    adds.append(dict(sec))
        if not adds:
            continue
        for sec in adds:
            pos = next((i for i, x in enumerate(out) if x.get("start") is not None and x["start"] > sec["start"]),
                       len(out))
            out.insert(pos, sec)
        filled.append({"start": t.start, "end": t.end})
    return out, filled


def _reduce(maps: List[Dict], boxes: List[Dict], source_type: str, t: P.Targets) -> Dict:
    all_sections = [s for m in maps for s in m["sections"]]
    all_keys = [k for m in maps for k in m["keyPoints"]]
    all_dps = [d for m in maps for d in m["dataPoints"]]
    topics = P.topic_sizes(boxes, source_type)
    prompt = P.reduce_prompt(
        total_chunks=len(boxes),
        merged_input=json.dumps({"sections": all_sections, "key_points": all_keys}, ensure_ascii=False),
        dps_input=json.dumps(all_dps, ensure_ascii=False),
        t=t,
        topic_lines=P.topic_budget_lines(topics, t.sections_budget),
    )
    messages = [{"role": "system", "content": P.REDUCE_SYSTEM}, {"role": "user", "content": prompt}]
    try:
        data = _ask_json(messages, "sum: reduce", lambda d: _has_overview(d) and _has_sections(d))
    except _AIFailed:
        raise js.JobError("ai_failed", "รวมสรุปไม่สำเร็จ กดลองใหม่ได้ (สรุปรายส่วนเก็บไว้แล้ว ทำแค่ขั้นรวม)")

    lo, hi = min(b["start"] for b in boxes), max(b["end"] for b in boxes)
    sections, filled = _fill_missing(_clean_sections(data.get("sections"), lo, hi), topics, maps)
    if filled:
        print(f"[SUM] เติมเรื่องที่หายจากผล Map: {filled}", flush=True)
    picked = SummarizeService._clean_data_points(data.get("data_points"))
    return {
        "overview": data["overview"].strip(),
        "keyPoints": _clean_keys(data.get("key_points"))[:t.kp_max],
        "sections": sections,
        "dataPoints": (picked or _unique_dps(all_dps))[:t.dp_max],
        "filledRanges": filled,
    }


# ---------------------------------------------------------------- ก้อนเดียว

def _single(box: Dict, source_type: str, t: P.Targets) -> Dict:
    ctx = box["text"]
    lo, hi, force, default = _box_ranges(box, source_type)
    try:
        d1 = _ask_json([{"role": "user", "content": P.single_sections_prompt(ctx, t)}],
                       "sum: single sections", _has_sections)
        sections = _clean_sections(d1.get("sections"), lo, hi, force_range=force, default_range=default)
        d2 = _ask_json([{"role": "system", "content": P.SINGLE_OVERVIEW_SYSTEM},
                        {"role": "user", "content": P.single_overview_prompt(ctx, sections, t)}],
                       "sum: single overview", _has_overview)
    except _AIFailed:
        raise js.JobError("ai_failed", "สรุปไม่สำเร็จ (AI ไม่ตอบกลับ) กดลองใหม่ได้")
    return {
        "overview": d2["overview"].strip(),
        "keyPoints": _clean_keys(d2.get("key_points"))[:t.kp_max],
        "sections": sections,
        "dataPoints": SummarizeService._clean_data_points(d2.get("data_points"))[:t.dp_max],
        "filledRanges": [],
    }


# ---------------------------------------------------------------- งานเบื้องหลัง

def _work(db, uid: str, doc_id: str, step: Callable[[str], None]) -> Dict:
    cover = docs_db.get_cover(uid, doc_id, db=db)
    if cover is None:
        raise js.JobError("not_found", "ไม่พบเอกสาร")
    try:
        boxes = docs_db.read_chunks(uid, doc_id, cover=cover, db=db)
    except docs_db.DocumentCorrupt as e:
        print(f"[SUM] เอกสาร {doc_id} เสียหาย: {e}", flush=True)
        raise js.JobError("document_corrupt", "ข้อมูลเอกสารเสียหาย อ่านเนื้อหาไม่ได้")

    source_type = cover.get("sourceType", "pdf")
    t = P.targets(P.budget_for(cover.get("charCount", 0)))
    if len(boxes) == 1:
        result = _single(boxes[0], source_type, t)
    else:
        step("map")
        maps = _map_all(db, uid, doc_id, boxes, source_type)
        step("reduce")
        result = _reduce(maps, boxes, source_type, t)

    log_user_event(uid, "summaries", {
        "docId": doc_id, "textLength": cover.get("charCount", 0), "chunks": len(boxes),
        "source": "document", "status": "success", "summary": result,
    })
    return {**result, "budget": t.budget, "textHash": cover.get("textHash"), "updatedAt": docs_db._now()}


def _db():
    try:
        return docs_db._get_db()
    except docs_db.DbUnavailable:
        raise SummaryError("db_unavailable", "ฐานข้อมูลยังไม่พร้อม", 503)


def _refs(db, uid: str, doc_id: str):
    cover_ref = docs_db._doc_ref(db, uid, doc_id)
    return cover_ref, cover_ref.collection("slots").document("summary")


def run(uid: str, doc_id: str, job_id: str) -> None:
    """รันงานสรุป 1 งาน (เรียกจาก BackgroundTasks) · ห้ามโยน error ออก"""
    t0 = time.perf_counter()
    try:
        db = docs_db._get_db()
    except Exception as e:  # DB หาย: งานค้าง running แล้ว 10 นาทีถือว่าพังเอง
        print(f"[SUM] เริ่มงานไม่ได้: {type(e).__name__}: {e}", flush=True)
        return
    cover_ref, slot_ref = _refs(db, uid, doc_id)

    def work(step):
        try:
            return _work(db, uid, doc_id, step)
        except Exception as e:
            log_user_event(uid, "summaries", {"docId": doc_id, "source": "document", "status": "error",
                                              "errorMessage": str(e)[:500]})
            raise

    js.run(db, slot_ref, job_id, work, cover_ref=cover_ref, cover_field=STATE_FIELD,
           cover_extra={"status": "active", "updatedAt": docs_db._now()}, label=f"summary {doc_id}")
    print(f"[TIME] {'sum: job ทั้งหมด':<22} {time.perf_counter() - t0:7.2f}s | {doc_id}", flush=True)


# ---------------------------------------------------------------- ประตู

def public_view(slot: Dict) -> Dict:
    """ช่องสรุปที่ส่งให้หน้าเว็บ (ไม่ส่ง jobId / budget / textHash / filledRanges)"""
    return {
        "job": js.view(slot.get("job")),
        "overview": slot.get("overview") or "",
        "keyPoints": slot.get("keyPoints") or [],
        "sections": [{k: s.get(k) for k in ("title", "summary", "start", "end")}
                     for s in slot.get("sections") or []],
        "dataPoints": slot.get("dataPoints") or [],
    }


def start(uid: str, doc_id: str) -> Tuple[Dict, Optional[str]]:
    """กดสรุป: จองงาน · คืน (สิ่งที่ตอบหน้าเว็บ, jobId ที่ต้องรันเบื้องหลัง หรือ None)
    เสร็จแล้ว = คืนผลเดิม · กำลังทำ = คืนสถานะ ไม่เริ่มใหม่ · ยังไม่เคย/พัง/ค้างเกิน 10 นาที = เริ่มงาน
    """
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    try:
        c = js.claim(db, slot_ref, once=True, cover_ref=cover_ref, cover_field=STATE_FIELD)
    except js.TargetMissing:
        raise SummaryError("not_found", "ไม่พบเอกสาร", 404)
    return public_view(c.slot), (c.job["jobId"] if c.outcome == "started" else None)


def get(uid: str, doc_id: str) -> Dict:
    """หน้าเว็บถามซ้ำทุก 2–3 วินาที · งานค้างเกิน 10 นาที จดเป็นพังตรงนี้"""
    db = _db()
    cover_ref, slot_ref = _refs(db, uid, doc_id)
    if not cover_ref.get().exists:
        raise SummaryError("not_found", "ไม่พบเอกสาร", 404)
    js.expire_if_stale(db, slot_ref, cover_ref=cover_ref, cover_field=STATE_FIELD)
    snap = slot_ref.get()
    return public_view(snap.to_dict() if snap.exists else {})
