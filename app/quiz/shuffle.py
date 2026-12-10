"""จัดรูปข้อสอบ + สลับตัวเลือก ที่หลังบ้าน (รอบ ง · 01-db-design กฎข้อ 1)

ย้ายมาจากหน้าเว็บ (frontend/src/services/api-helpers.ts `normalizeFromAPI` + `shuffleAndRemapBatch`)
เพราะงานออกข้อสอบทำเบื้องหลังแล้วหลังบ้านเขียนข้อสอบลง DB เอง จึงต้องสลับก่อนเขียน
วิธีเหมือนเดิม: สลับลำดับข้อในชุด แล้วสลับตัวเลือกของปรนัยทีละข้อ ย้ายเฉลยตามตัวเลือกที่ถูก
ผลที่เก็บใน DB = ผลที่จอแสดง (เทสต์ใน tests/test_quiz_shuffle.py)
"""
import random
import re
from typing import Dict, List, Optional

LETTERS = ["ก", "ข", "ค", "ง", "จ", "ฉ"]
_LABEL = re.compile(r"^\s*[กขคงจฉ]\s*[).]\s*")
_TRUE = {"true", "t", "1", "yes", "y", "จริง", "ถูก"}
_FALSE = {"false", "f", "0", "no", "n", "เท็จ", "ผิด"}


def strip_label(text: str) -> str:
    """ตัดหัว "ก) " / "ข. " ออก (AI เขียนมาตามตัวอย่างใน prompt · สลับแล้วตัวอักษรจะผิดที่)"""
    return _LABEL.sub("", str(text)).strip()


def tf_answer(value) -> Optional[str]:
    """เฉลยถูก/ผิดเป็น "true" / "false" · อ่านไม่ออก = None"""
    v = str(value or "").strip().lower()
    if v in _TRUE:
        return "true"
    if v in _FALSE:
        return "false"
    return None


def clean(q: Dict) -> Optional[Dict]:
    """ข้อจาก AI → รูปมาตรฐานก่อนสลับ (ใช้ไม่ได้ = None)

    ปรนัย: ตัดหัวตัวอักษร · เฉลยเป็นตัวอักษรในช่วงตัวเลือก · ตัวเลือกไม่ว่างไม่ซ้ำ
    ถูก/ผิด: เฉลย true / false · ไม่มีตัวเลือก
    """
    qtype = str(q.get("type") or "").strip().lower()
    question = str(q.get("question") or "").strip()
    if not question or qtype not in ("mcq", "tf"):
        return None
    out = {"type": qtype, "question": question, "explain": str(q.get("explain") or "").strip()}
    if qtype == "tf":
        ans = tf_answer(q.get("answer"))
        if ans is None:
            return None
        return {**out, "choices": None, "answer": ans}
    choices = [strip_label(c) for c in (q.get("choices") or [])]
    if len(choices) < 2 or any(not c for c in choices) or len(set(choices)) != len(choices):
        return None
    ans = str(q.get("answer") or "").strip()
    if ans not in LETTERS[:len(choices)]:
        return None
    return {**out, "choices": choices, "answer": ans}


def shuffle_choices(q: Dict, rng: random.Random) -> Dict:
    """สลับตัวเลือกของปรนัย 1 ข้อ แล้วย้ายเฉลยไปตามข้อความของตัวที่ถูก (ถูก/ผิดคืนเดิม)"""
    if q.get("type") != "mcq" or not q.get("choices"):
        return dict(q)
    choices = list(q["choices"])
    correct = LETTERS.index(q["answer"])
    order = list(range(len(choices)))
    rng.shuffle(order)
    return {**q, "choices": [choices[i] for i in order], "answer": LETTERS[order.index(correct)]}


def shuffle_batch(items: List[Dict], rng: Optional[random.Random] = None) -> List[Dict]:
    """สลับลำดับข้อในชุด + สลับตัวเลือกทุกข้อ (เหมือน shuffleAndRemapBatch ของหน้าเว็บเดิม)"""
    rng = rng or random.Random()
    out = [dict(q) for q in items]
    rng.shuffle(out)
    return [shuffle_choices(q, rng) for q in out]


def correct_text(q: Dict) -> str:
    """ข้อความของคำตอบที่ถูก (ปรนัย = ข้อความตัวเลือก · ถูก/ผิด = จริง / เท็จ)"""
    if q.get("type") == "mcq":
        i = LETTERS.index(q["answer"])
        return q["choices"][i]
    return "จริง" if q.get("answer") == "true" else "เท็จ"
