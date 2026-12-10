"""ออกข้อสอบโหมดประยุกต์แบบใหม่ (รอบ ง3 · ไฟล์ไอเดีย 04)

ออกข้อปกติก่อน (generator.py ระดับเดียวกับที่ผู้ใช้เลือก) แล้วให้ AI แปลงเป็นข้อประยุกต์
1. ข้อปกติ = ปรนัยเสมอ (ถูก/ผิดประยุกต์สร้างจากปรนัยที่แปลงแล้ว) · ข้อที่ขอเผื่อเกินมา = ข้อสำรอง
2. แปลงชุดละ 8 ข้อ หลายชุดพร้อมกัน · แต่ละข้อแนบ 2 หน้าที่ตรงที่สุด (โค้ดนับคำซ้ำ) ≤ 4,000 ตัวอักษร
3. แปลงไม่ได้ (cannot_apply / รูปแบบใช้ไม่ได้ / AI ล่ม 2 ครั้ง) → ทิ้ง · แปลงข้อสำรองแทน ·
   หมดแล้วออกข้อปกติเพิ่มอีก 1 รอบ (เก็บตกแบบ 03 · กันซ้ำด้วยข้อต้นฉบับที่ลองไปแล้ว)
4. ใช้เฉลยของ AI ตัวที่แปลงเลย ไม่มีขั้นตรวจ · หลังบ้านสลับตัวเลือกตอนเขียน (doc_quiz)
5. ถูก/ผิด: โค้ดกำหนดจริง/เท็จสลับกัน · AI เขียนประโยค · ใช้ตัวเลือกผิดฝั่ง = ทิ้ง
6. เก็บข้อต้นฉบับใน `base` · ก้อน/หน้าใช้ของข้อต้นฉบับ
prompt: app/quiz/prompts/convert.py (เจ้าของ OK แล้ว 2026-12-10)
"""
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Dict, List, Optional, Tuple

from app.chunking import topic_chunker as tc
from app.quiz import generator as G
from app.quiz import shuffle as S
from app.quiz.models import GenInput, GenOutput
from app.quiz.prompts import convert as CP
from app.quiz.quiz_service import QuizService as Q
from app.shared.config import settings
from app.shared.text import safe_json_loads

BATCH = 8                 # ข้อต่อการเรียก AI 1 ครั้ง (ไฟล์ไอเดีย 04)
REF_LIMIT = 4000          # เนื้อหาอ้างอิงต่อข้อ
REF_PAGES = 2
EXTRA_GEN_ROUNDS = 1      # ข้อสำรองหมดแล้ว ออกข้อปกติเพิ่มได้อีกกี่รอบ
MAX_CONVERT_ROUNDS = 4    # รอบแปลงสูงสุด (กันเอกสารที่แปลงไม่ได้เลยกินเงินไม่จบ · ปกติแปลงไม่ได้ราว 3% รอบ 2 ก็ครบ)
TF_BASE_CHOICES = 4       # ถูก/ผิดประยุกต์ เริ่มจากปรนัย 4 ตัวเลือก


# ---------------------------------------------------------------- เนื้อหาอ้างอิง (ไม่เรียก AI)

def _bigrams(text: str) -> set:
    t = re.sub(r"\s+", "", text or "")
    return {t[i:i + 2] for i in range(len(t) - 1)}


def ref_pages(chunk_text: str, source_type: str, query: str,
              n: int = REF_PAGES, limit: int = REF_LIMIT) -> str:
    """2 หน้าในก้อนที่มีคำตรงกับข้อนั้นมากที่สุด เรียงตามหน้า ≤ limit ตัวอักษร
    PDF ใช้หน้าจริงพร้อมป้าย [หน้า N] (ป้ายเป็นเนื้อหาของเอกสารเอง แบบเดียวกับโหมดปกติ) ·
    ข้อความพิมพ์เองใช้หน้าจำลองไม่มีป้าย
    """
    pages = tc.split_pages(chunk_text, source_type) or []
    if not pages:
        return chunk_text[:limit]
    q = _bigrams(query)
    ranked = sorted(pages, key=lambda p: -len(q & _bigrams(p.body)))[:n]
    ranked.sort(key=lambda p: p.no)
    if source_type == "pdf":
        out = "\n\n".join(f"[หน้า {p.no}]\n{p.body}" for p in ranked)
    else:
        out = "\n\n".join(p.body for p in ranked)
    return out[:limit]


def _base(q: Dict) -> Dict:
    return {"question": q["question"], "choices": list(q["choices"]), "answer": q["answer"]}


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", S.strip_label(str(text or ""))).lower()


# ---------------------------------------------------------------- งาน 1 ครั้ง

class _Applied:
    def __init__(self, inp: GenInput):
        self.inp = inp
        self.req = inp.req
        self.cc = self.req.choices if self.req.type == "mcq" else TF_BASE_CHOICES
        self.boxes = {b["no"]: b for b in inp.boxes}
        self.source_type = inp.cover.get("sourceType") or "pdf"
        self.lock = threading.Lock()
        self.ai_calls = 0
        self.ai_errors = 0

    # ---------- AI + ลองใหม่ 1 ครั้ง + เส้นตายงาน (ตัวเรียกเดียวกับ generator)
    def _ask(self, prompt: str, label: str) -> Optional[Dict]:
        for attempt in range(1, G.AI_ATTEMPTS + 1):
            if time.monotonic() >= self.inp.deadline:
                print(f"[QUIZ] {label}: เลยเวลางานแล้ว ไม่เรียก AI ใหม่", flush=True)
                return None
            with self.lock:
                self.ai_calls += 1
            try:
                r = G._create(model=settings.AI_MODEL, messages=[{"role": "user", "content": prompt}],
                              temperature=0.3, response_format={"type": "json_object"})
                return safe_json_loads(r.choices[0].message.content, {"items": []})
            except Exception as e:
                with self.lock:
                    self.ai_errors += 1
                print(f"[QUIZ] {label}: {type(e).__name__}: {str(e)[:160]} (ครั้งที่ {attempt})", flush=True)
        return None

    @staticmethod
    def _by_id(data: Optional[Dict]) -> Dict[int, Dict]:
        out = {}
        for x in (data or {}).get("items") or []:
            try:
                out[int(x.get("id"))] = x
            except (TypeError, ValueError, AttributeError):
                continue
        return out

    @staticmethod
    def _parallel(fn, chunks: List[List]) -> List:
        if not chunks:
            return []
        with ThreadPoolExecutor(max_workers=len(chunks)) as pool:
            return list(pool.map(fn, chunks))

    # ---------- ขั้นแปลงปรนัย
    def _convert_batch(self, bases: List[Dict]) -> List[Optional[Dict]]:
        items = []
        for i, q in enumerate(bases, 1):
            box = self.boxes.get(q.get("sourceChunk"))
            text = box["text"] if box else ""
            query = " ".join([q["question"], S.correct_text(q), q.get("explain") or ""])
            items.append(CP.convert_item(i, q, ref_pages(text, self.source_type, query)))
        got = self._by_id(self._ask(CP.convert_mcq_prompt(self.req.difficulty, self.cc, items), "แปลงข้อ"))
        out: List[Optional[Dict]] = []
        for i, q in enumerate(bases, 1):
            c = got.get(i)
            if not c or c.get("cannot_apply") is True:
                out.append(None)
                continue
            mcq = S.clean({"type": "mcq", "question": c.get("question"), "choices": c.get("choices"),
                           "answer": c.get("answer"), "explain": c.get("explain")})
            if (mcq is None or len(mcq["choices"]) != self.cc or not mcq["explain"]
                    or Q._has_banned_choice(mcq)):
                out.append(None)
                continue
            out.append({**mcq, "sourceChunk": q.get("sourceChunk"), "sourcePages": q.get("sourcePages") or "",
                        "base": _base(q)})
        return out

    def convert(self, bases: List[Dict]) -> List[Optional[Dict]]:
        chunks = [bases[i:i + BATCH] for i in range(0, len(bases), BATCH)]
        return [x for part in self._parallel(self._convert_batch, chunks) for x in part]

    # ---------- ขั้นเขียนถูก/ผิดจากปรนัยประยุกต์
    def _tf_batch(self, pairs: List[Tuple[Dict, bool]]) -> List[Optional[Dict]]:
        items = [CP.tf_item(i, q, want) for i, (q, want) in enumerate(pairs, 1)]
        got = self._by_id(self._ask(CP.tf_from_mcq_prompt(items), "เขียนถูก/ผิด"))
        out: List[Optional[Dict]] = []
        for i, (q, want) in enumerate(pairs, 1):
            t = got.get(i) or {}
            statement = str(t.get("statement") or "").strip()
            used = _norm(t.get("used_choice"))
            right = _norm(S.correct_text(q))
            if not statement or (used and (used == right) != want):
                out.append(None)        # ไม่มีประโยค หรือใช้ตัวเลือกผิดฝั่ง
                continue
            out.append({"type": "tf", "question": statement, "choices": None,
                        "answer": "true" if want else "false", "explain": str(t.get("explain") or "").strip(),
                        "sourceChunk": q["sourceChunk"], "sourcePages": q["sourcePages"], "base": q["base"]})
        return out

    def to_tf(self, mcqs: List[Dict], start_true: bool) -> List[Optional[Dict]]:
        pairs = [(q, (j % 2 == 0) == start_true) for j, q in enumerate(mcqs)]
        chunks = [pairs[i:i + BATCH] for i in range(0, len(pairs), BATCH)]
        return [x for part in self._parallel(self._tf_batch, chunks) for x in part]

    # ---------- ข้อปกติ (ต้นฉบับ)
    def normal(self, count: int, tried: List[Dict]) -> GenOutput:
        req = replace(self.req, type="mcq", mode="source", choices=self.cc, count=count)
        pseudo = [{"type": "mcq", "question": q["question"], "choices": q["choices"], "answer": q["answer"],
                   "explain": q.get("explain") or "", "sourceChunk": q.get("sourceChunk"), "base": None}
                  for q in tried]
        out = G.generate(replace(self.inp, req=req, existing=list(self.inp.existing) + pseudo))
        self.ai_calls += out.ai_calls
        self.ai_errors += out.ai_errors
        return out


def generate(inp: GenInput) -> GenOutput:
    run = _Applied(inp)
    req = inp.req
    out = run.normal(req.count, [])
    pool = deque(out.items)
    spares = deque(out.spares)
    tried: List[Dict] = []          # ข้อต้นฉบับที่ลองแปลงแล้ว (สำเร็จหรือไม่ก็ตาม)
    result: List[Dict] = []
    gen_rounds = 0
    rounds = 0
    n_true = 0

    while len(result) < req.count and rounds < MAX_CONVERT_ROUNDS and time.monotonic() < inp.deadline:
        need = req.count - len(result)
        if not pool:
            if spares:
                pool = spares
                spares = deque()
            elif gen_rounds < EXTRA_GEN_ROUNDS:
                gen_rounds += 1
                more = run.normal(need, tried)
                pool, spares = deque(more.items), deque(more.spares)
                if not pool:
                    break
            else:
                break
        bases = [pool.popleft() for _ in range(min(need, len(pool)))]
        tried += bases
        rounds += 1
        inp.step("convert")
        converted = run.convert(bases)
        ok = [c for c in converted if c]
        dropped = len(bases) - len(ok)
        if req.type == "tf" and ok:
            tfs = [t for t in run.to_tf(ok, start_true=(n_true * 2 <= len(result))) if t]
            dropped += len(ok) - len(tfs)
            ok = tfs
        print(f"[QUIZ] แปลง {len(bases)} ข้อ ได้ {len(ok)} ทิ้ง {dropped} · ข้อสำรองเหลือ {len(pool) + len(spares)}",
              flush=True)
        for q in ok[:need]:
            result.append(q)
            n_true += q["answer"] == "true"

    return GenOutput(items=result, ai_calls=run.ai_calls, ai_errors=run.ai_errors)
