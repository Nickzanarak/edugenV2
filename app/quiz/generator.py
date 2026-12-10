"""ออกข้อสอบโหมดปกติแบบใหม่ (รอบ ง · ไฟล์ไอเดีย 03 · 01-db-design §6.4, §7)

ต่างจากแบบเดิม (quiz_service._generate_batch) ตรงที่
1. ส่งให้ AI ทั้งก้อน (เลิกตัดเหลือ 30,000 ตัวอักษร)
2. แบ่งจำนวนข้อให้ก้อนตามกติกาเจ้าของ: ข้อพอแบ่งเท่ากัน เศษไปก้อนที่ห่างกัน ·
   ข้อไม่พอเลือกก้อนที่ใช้น้อยก่อนแบบเว้นระยะ (นับจาก sourceChunk ของข้อเดิมใน DB)
3. หัวข้อคำใบ้แยกทีละก้อน ดึงครั้งแรกที่ก้อนถูกหยิบแล้วเก็บในกล่อง เลือกแบบเว้นระยะ
4. เก็บตกจากหลายก้อนที่ใช้น้อย (ไม่กลับไปก้อนที่เพิ่งได้ไม่ครบ) 3 รอบ
5. ก้อนที่ AI ล่ม ลองใหม่ 1 ครั้ง · ยังไม่ครบ = คืนเท่าที่ได้ (job.added บอกจำนวน)
6. ก้อนจากทางสำรอง (method = fallback) เติมบรรทัดสั่งให้กระจาย

ข้อความ prompt ใช้ตัวสร้างเดิม (_gen_mcq_once / _gen_tf_once) ข้อความเดิมทุกตัวอักษร
ที่มาของข้อ (sourceChunk / sourcePages) ติดหลังขั้น AI เท่านั้น ไม่เข้า prompt (กฎ 4)
"""
import datetime
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Set, Tuple

from app.quiz import prompts as P
from app.quiz import shuffle as S
from app.quiz.models import GenInput, GenOutput
from app.quiz.nlp import similar
from app.quiz.quiz_service import QuizService as Q
from app.shared import ai_service
from app.shared.config import settings
from app.shared.text import safe_json_loads

MAIN_TRIES = 3            # ลองซ้ำต่อก้อน (เหมือนเดิม)
MAIN_TRIES_SINGLE = 6     # เอกสารก้อนเดียว (เหมือนเดิม)
TOPUP_ROUNDS = 3          # เก็บตกจากหลายก้อน
TOPUP_TRIES = 1           # ต่อก้อนต่อรอบเก็บตก
AI_ATTEMPTS = 2           # ครั้งแรก + ลองใหม่ 1 ครั้งเมื่อ AI ล่ม
EXTRA_ASK = 5             # ขอเผื่อเกินไป 5 ข้อ (เหมือนเดิม)

# บรรทัดสั่งให้กระจาย สำหรับก้อนที่มาจากทางสำรอง (ไฟล์ไอเดีย 03 ข้อ 4)
# ★ เจ้าของอนุมัติข้อความนี้แล้ว (2026-12-10) · แก้ข้อความต้องถามเจ้าของก่อน
SPREAD_LINE = "ให้ข้อสอบกระจายทั่วเนื้อหาที่ให้มา ไล่ตั้งแต่ต้นจนถึงท้ายเนื้อหา ห้ามถามบทเดียวกันซ้ำจนกว่าจะถามครบทุกบท"


# ---------------------------------------------------------------- กติกาเลือก (ไม่เรียก AI)

def spaced(pool: List, k: int) -> List:
    """เลือก k ตัวจาก pool ให้อยู่ห่างกัน: ตัวที่ ⌊(i + 0.5) × c ÷ k⌋ เมื่อ i = 0 ถึง k − 1"""
    c = len(pool)
    k = min(k, c)
    return [pool[(2 * i + 1) * c // (2 * k)] for i in range(k)]


def pick_chunks(nos: List[int], k: int, usage: Counter) -> List[int]:
    """เลือก k ก้อน: ใช้น้อยก่อน · ในกลุ่มที่ใช้เท่ากันเลือกแบบเว้นระยะ"""
    chosen: List[int] = []
    for level in sorted({usage.get(no, 0) for no in nos}):
        want = k - len(chosen)
        if want <= 0:
            break
        tier = [no for no in nos if usage.get(no, 0) == level]
        chosen += tier if len(tier) <= want else spaced(tier, want)
    return sorted(chosen)


def split_quota(nos: List[int], n: int, usage: Counter) -> Dict[int, int]:
    """แบ่ง n ข้อให้ก้อน (เรียงตามหน้า) · ข้อพอ: เท่ากัน เศษไปก้อนที่ห่างกัน · ข้อไม่พอ: ก้อนละ 1"""
    m = len(nos)
    if m == 0 or n <= 0:
        return {}
    if n >= m:
        base, rem = divmod(n, m)
        extra = set(pick_chunks(nos, rem, usage))
        return {no: base + (1 if no in extra else 0) for no in nos}
    return {no: 1 for no in pick_chunks(nos, n, usage)}


def pick_hints(n_items: int, used: Set[int], k: int) -> Tuple[List[int], List[int]]:
    """เลือก k หัวข้อแบบเว้นระยะจากที่ยังไม่ใช้ · หมดแล้ววนใหม่
    คืน (ลำดับที่เลือก, used ชุดใหม่)
    """
    k = min(k, n_items)
    unused = [i for i in range(n_items) if i not in used]
    if len(unused) >= k:
        chosen = spaced(unused, k)
        return chosen, sorted(set(used) | set(chosen))
    rest = [i for i in range(n_items) if i not in unused]
    more = spaced(rest, k - len(unused))
    return sorted(unused + more), sorted(more)       # รอบใหม่นับเฉพาะตัวที่หยิบซ้ำ


def answer_text(q: Dict) -> str:
    """เฉลยเป็นข้อความ แบบเดียวกับ toExcludeItem ของหน้าเว็บเดิม
    ปรนัย = ข้อความตัวเลือกที่ถูก · ถูก/ผิด = จริง / เท็จ (+ เหตุผล ถ้ามี)
    """
    if q.get("choices"):
        ans = str(q.get("answer") or "")
        i = S.LETTERS.index(ans) if ans in S.LETTERS else -1
        return q["choices"][i] if 0 <= i < len(q["choices"]) else ans
    text = "จริง" if S.tf_answer(q.get("answer")) == "true" else "เท็จ"
    return f"{text} ({q['explain']})" if q.get("explain") else text


def exclude_items(existing: List[Dict]) -> List[Dict[str, str]]:
    """รายการกันซ้ำ = ข้อเก่าทุกข้อของเอกสาร (ทั้งสองชนิด) แล้วต่อด้วยข้อต้นฉบับของข้อประยุกต์"""
    out = [{"question": q["question"], "answer": answer_text(q)} for q in existing if q.get("question")]
    out += [{"question": q["base"]["question"], "answer": answer_text(q["base"])}
            for q in existing if q.get("base") and q["base"].get("question")]
    return out


def page_label(box: Dict, cover: Dict) -> str:
    """ช่วงหน้าของก้อน "หน้า 1-6" · ข้อความพิมพ์เอง (ไม่มีป้ายหน้า) = "" """
    if cover.get("sourceType") != "pdf" or box.get("start") is None:
        return ""
    s, e = box["start"], box.get("end", box["start"])
    return f"หน้า {s}" if s == e else f"หน้า {s}-{e}"


# ---------------------------------------------------------------- เรียก AI

def _create(**kwargs):
    """เรียก AI 1 ครั้ง (งานเบื้องหลังตั้งเวลารอเอง ไลบรารีไม่ลองซ้ำ) + เวลา/โทเคนลง log"""
    t0 = time.perf_counter()
    r = ai_service.create_once(timeout=settings.QUIZ_AI_TIMEOUT, **kwargs)
    u = getattr(r, "usage", None)
    tokens = f"เข้า {u.prompt_tokens} ออก {u.completion_tokens}" if u else ""
    print(f"[TIME] {'quiz: AI 1 ครั้ง':<22} {time.perf_counter() - t0:7.2f}s | {tokens}", flush=True)
    return r


class _Run:
    """งานออกข้อ 1 ครั้ง: เก็บตัวนับ AI และของที่ทุกก้อนใช้ร่วมกัน"""

    def __init__(self, inp: GenInput):
        self.inp = inp
        self.req = inp.req
        self.boxes = {b["no"]: b for b in inp.boxes}
        self.lock = threading.Lock()
        self.ai_calls = 0
        self.ai_errors = 0
        self.threshold = settings.NEAR_DUP_THRESHOLD
        method = (inp.cover.get("chunking") or {}).get("method")
        self.spread = SPREAD_LINE if method == "fallback" else ""
        self.exclude = exclude_items(inp.existing)

    # ---------- AI + ลองใหม่ 1 ครั้ง + เส้นตายงาน
    def ai(self, fn, label: str):
        for attempt in range(1, AI_ATTEMPTS + 1):
            if time.monotonic() >= self.inp.deadline:
                print(f"[QUIZ] {label}: เลยเวลางานแล้ว ไม่เรียก AI ใหม่", flush=True)
                return None
            with self.lock:
                self.ai_calls += 1
            try:
                return fn()
            except Exception as e:
                with self.lock:
                    self.ai_errors += 1
                print(f"[QUIZ] {label}: {type(e).__name__}: {str(e)[:160]} (ครั้งที่ {attempt})", flush=True)
        return None

    # ---------- หัวข้อคำใบ้รายก้อน
    def _save_topics(self, no: int, topics: Dict) -> None:
        try:
            self.inp.save_topics(no, topics)
        except Exception as e:  # เก็บไม่ได้ไม่ทำให้งานพัง (ครั้งหน้าใช้ใหม่/ดึงใหม่)
            print(f"[QUIZ] เก็บหัวข้อก้อน {no} ไม่ได้: {type(e).__name__}: {e}", flush=True)

    def ensure_topics(self, no: int) -> None:
        box = self.boxes[no]
        if box.get("topics") is not None:
            return
        prompt = Q.topics_prompt(box["text"].strip())

        def call():
            r = _create(model=settings.AI_MODEL, messages=[{"role": "user", "content": prompt}],
                        temperature=0.2, response_format={"type": "json_object"})
            data = safe_json_loads(r.choices[0].message.content, {"topics": []})
            return [str(t).strip() for t in (data.get("topics") or []) if str(t).strip()]

        items = self.ai(call, f"หัวข้อก้อน {no}")
        if items is None:
            return                      # ดึงไม่ได้: รอบนี้ไม่มีคำใบ้ ไม่เก็บ ครั้งหน้าลองใหม่
        topics = {"items": items, "used": [], "createdAt": datetime.datetime.now(datetime.timezone.utc)}
        box["topics"] = topics
        self._save_topics(no, topics)

    def take_hints(self, no: int, k: int) -> Optional[List[str]]:
        topics = self.boxes[no].get("topics")
        items = (topics or {}).get("items") or []
        if not items or k <= 0:
            return None
        chosen, used = pick_hints(len(items), set(topics.get("used") or []), k)
        topics["used"] = used
        self._save_topics(no, topics)
        return [items[i] for i in chosen]

    # ---------- ออกข้อจากก้อนเดียว
    def from_chunk(self, no: int, quota: int, tries: int,
                   extra_exclude: List[Dict]) -> Tuple[List[Dict], List[Dict]]:
        """คืน (ข้อที่ได้ ≤ quota, ข้อสำรอง = ข้อที่ผ่านแต่เกินโควตา จากการขอเผื่อ)"""
        box, req = self.boxes[no], self.req
        pages = page_label(box, self.inp.cover)
        got: List[Dict] = []
        spare: List[Dict] = []
        for t in range(tries):
            need = quota - len(got)
            if need <= 0:
                break
            hints = self.take_hints(no, need)
            excl = self.exclude + extra_exclude + [{"question": q["question"], "answer": answer_text(q)}
                                                   for q in got]

            def call():
                if req.type == "mcq":
                    return Q._gen_mcq_once(box["text"], need + EXTRA_ASK, excl, hints, req.difficulty,
                                           req.choices, P.MODE_SOURCE, whole=True, spread=self.spread,
                                           create=_create)
                return Q._gen_tf_once(box["text"], need + EXTRA_ASK, excl, hints, req.difficulty,
                                      P.MODE_SOURCE, whole=True, spread=self.spread, create=_create)

            batch = self.ai(call, f"ก้อน {no} รอบ {t + 1}")
            if batch is None:
                break                   # ล่มสองครั้งติด หรือเลยเวลา: ก้อนนี้พอแค่นี้
            for raw in batch:
                q = S.clean({**raw, "type": req.type})
                if q is None or any(similar(q["question"], g["question"]) >= self.threshold for g in got + spare):
                    continue
                item = {**q, "sourceChunk": no, "sourcePages": pages, "base": None}
                (got if len(got) < quota else spare).append(item)
        return got, spare


def generate(inp: GenInput) -> GenOutput:
    """ออกข้อสอบโหมดปกติ คืนข้อที่ผ่านแล้ว (ยังไม่สลับ) ไม่เกินจำนวนที่ขอ"""
    run = _Run(inp)
    req = inp.req
    nos = sorted(run.boxes)
    usage = Counter(q.get("sourceChunk") for q in inp.existing if q.get("sourceChunk") in run.boxes)
    collected: List[Dict] = []
    spares: List[Dict] = []        # ข้อที่ผ่านแต่เกินโควตา (โหมดประยุกต์ใช้แทนข้อที่แปลงไม่ได้)
    short: Set[int] = set()        # ก้อนที่ได้ไม่ครบในงานนี้ (เก็บตกไม่กลับไปขอซ้ำ)

    for rnd in range(1 + TOPUP_ROUNDS):
        need = req.count - len(collected)
        if need <= 0 or (rnd and time.monotonic() >= inp.deadline):
            break
        if rnd == 0:
            plan = split_quota(nos, need, usage)
            tries = MAIN_TRIES_SINGLE if len(nos) == 1 else MAIN_TRIES
        else:
            cand = [no for no in nos if no not in short]
            if not cand:
                break
            now_usage = usage + Counter(q["sourceChunk"] for q in collected)
            plan = split_quota(cand, need, now_usage)
            tries = TOPUP_TRIES
        picked = sorted(no for no, k in plan.items() if k > 0)
        print(f"[QUIZ] รอบ {rnd} ขาด {need} ข้อ · ก้อน {[(no, plan[no]) for no in picked]}", flush=True)

        missing = [no for no in picked if run.boxes[no].get("topics") is None]
        if missing:
            inp.step("topics")
            with ThreadPoolExecutor(max_workers=len(missing)) as pool:
                list(pool.map(run.ensure_topics, missing))

        inp.step("questions" if rnd == 0 else "topup")
        extra = [{"question": q["question"], "answer": answer_text(q)} for q in collected]
        with ThreadPoolExecutor(max_workers=len(picked)) as pool:
            results = list(pool.map(lambda no: run.from_chunk(no, plan[no], tries, extra), picked))

        for no, (got, spare) in zip(picked, results):
            if len(got) < plan[no]:
                short.add(no)
            for q in got:
                if len(collected) >= req.count:
                    spares.append(q)
                    continue
                if any(similar(q["question"], c["question"]) >= run.threshold for c in collected):
                    continue            # แต่ละก้อนมองไม่เห็นกัน ตัดข้อซ้ำข้ามก้อนตอนรวม
                collected.append(q)
            spares += spare

    # ข้อสำรองต้องไม่ซ้ำข้อที่ได้ และไม่ซ้ำกันเอง
    kept: List[Dict] = []
    for q in spares:
        if not any(similar(q["question"], c["question"]) >= run.threshold for c in collected + kept):
            kept.append(q)
    return GenOutput(items=collected, ai_calls=run.ai_calls, ai_errors=run.ai_errors, spares=kept)
