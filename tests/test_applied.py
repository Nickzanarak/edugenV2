"""เทสต์โหมดประยุกต์แบบใหม่ (app/quiz/applied.py · รอบ ง3)
Firestore ปลอม · AI ปลอม · ไม่เสียเงิน

กติกา (ไฟล์ไอเดีย 04):
- ออกข้อปกติก่อน (ระดับตามที่ผู้ใช้เลือก) แล้วแปลง ชุดละ 8 ข้อ · แนบ 2 หน้าที่ตรงที่สุด ≤ 4,000 ตัวอักษร
- แปลงไม่ได้ → ทิ้ง ใช้ข้อสำรอง → หมดแล้วออกข้อปกติเพิ่ม 1 รอบ
- ถูก/ผิดสร้างจากปรนัยที่แปลงแล้ว จริง/เท็จครึ่งต่อครึ่ง โค้ดเป็นคนกำหนดเฉลย
- เก็บข้อต้นฉบับใน base · ก้อน/หน้าใช้ของข้อต้นฉบับ · ไม่ส่ง base ให้หน้าเว็บ
"""
import json
import re
import time
from collections import Counter

import pytest

import app.db.documents as dd
import app.jobs.job_service as js
import app.quiz.applied as A
import app.quiz.doc_quiz as dq
import app.quiz.generator as G
from app.quiz import shuffle as S
from app.quiz.prompts import convert as CP
from tests.fake_firestore import FakeFirestore, fake_transactional
from tests.test_quiz_generator import UID, FakeAI, _inp, _make_doc, _resp


class AppliedAI(FakeAI):
    """AI ปลอมที่ตอบได้ทั้งออกข้อปกติ (ของ FakeAI) แปลงข้อ และเขียนถูก/ผิด

    cannot[k] = เลขข้อในการแปลงครั้งที่ k ที่ตอบ cannot_apply (k นับจาก 0) · cannot_all = ทุกข้อแปลงไม่ได้
    tf_wrong[k] = เลขข้อในการเขียนถูก/ผิดครั้งที่ k ที่ใช้ตัวเลือกผิดฝั่ง
    """

    def __init__(self):
        super().__init__()
        self.cannot = {}
        self.cannot_all = False
        self.tf_wrong = {}
        self.converts = []     # prompt แปลงแต่ละครั้ง
        self.tfs = []

    @staticmethod
    def _blocks(body):
        return [(int(m.group(1)), m.group(2)) for m in
                re.finditer(r"\[ข้อ (\d+)\](.*?)(?=\n\[ข้อ \d+\]|\Z)", body, re.S)]

    def __call__(self, **kw):
        prompt = kw["messages"][-1]["content"]
        if prompt.startswith("แปลงข้อสอบปรนัยต่อไปนี้"):
            k = len(self.converts)
            self.converts.append(prompt)
            self.calls.append(("convert", 0, prompt))
            cc = int(re.search(r"มีตัวเลือก (\d) ตัว", prompt).group(1))
            items = []
            for no, blk in self._blocks(prompt.split("ข้อที่ต้องแปลง:\n", 1)[1]):
                if self.cannot_all or no in self.cannot.get(k, ()):
                    items.append({"id": no, "cannot_apply": True})
                    continue
                orig = re.search(r"คำถามเดิม: (.*)", blk).group(1)
                items.append({"id": no, "cannot_apply": False, "question": f"ประยุกต์ของ {orig}",
                              "explain": "คิดแบบนี้", "choices": [f"ใหม่ {no}-{j}" for j in range(cc)],
                              "answer": "ก"})
            return _resp(json.dumps({"items": items}, ensure_ascii=False))
        if prompt.startswith("เขียนข้อสอบถูก/ผิด จากข้อสอบปรนัย"):
            k = len(self.tfs)
            self.tfs.append(prompt)
            self.calls.append(("tf_from_mcq", 0, prompt))
            items = []
            for no, blk in self._blocks(prompt.split("ข้อสอบ:\n", 1)[1]):
                want_true = blk.startswith(" (ใช้ตัวเลือกที่ถูก)")
                choices = re.findall(r"^[ก-ฉ]\) (.*)$", blk, re.M)
                key = re.search(r"เฉลย: (.)", blk).group(1)
                right = choices[S.LETTERS.index(key)]
                wrong = next(c for c in choices if c != right)
                use_right = want_true != (no in self.tf_wrong.get(k, ()))
                items.append({"id": no, "used_choice": right if use_right else wrong,
                              "statement": f"ประโยคข้อ {no} ใช้ {right if use_right else wrong}",
                              "explain": "เพราะ"})
            return _resp(json.dumps({"items": items}, ensure_ascii=False))
        return super().__call__(**kw)


@pytest.fixture
def env(monkeypatch):
    db = FakeFirestore()
    ai = AppliedAI()
    monkeypatch.setattr(dd, "_get_db", lambda: db)
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    monkeypatch.setattr(G, "_create", ai)
    return db, ai


def _ainp(doc, **req):
    return _inp(doc, **{"mode": "applied", **req})


# ---------------------------------------------------------------- เนื้อหาอ้างอิง

def test_ref_pages_picks_two_best_pages_in_order():
    text = "\n\n".join(f"[หน้า {i}]\n" + body for i, body in
                       enumerate(["แมวกินปลา", "สูตรดัชนีมวลกาย น้ำหนักหารส่วนสูง", "ดาวอังคาร",
                                  "เกณฑ์ดัชนีมวลกายของคนไทย"], start=1))
    out = A.ref_pages(text, "pdf", "ดัชนีมวลกาย คำนวณจากน้ำหนักและส่วนสูง")
    assert out.startswith("[หน้า 2]") and "[หน้า 4]" in out and "แมว" not in out
    assert len(A.ref_pages("ก" * 9000, "text", "ก")) <= A.REF_LIMIT          # หน้าจำลอง 2 หน้า
    assert len(A.ref_pages("[หน้า 1]\n" + "ก" * 5000, "pdf", "ก")) == A.REF_LIMIT   # ยาวเกินตัดที่ 4,000


# ---------------------------------------------------------------- ปรนัยประยุกต์

def test_applied_mcq_converts_normal_questions(env):
    db, ai = env
    doc = _make_doc()
    out = A.generate(_ainp(doc, count=5, choices=5, difficulty="hard"))
    assert len(out.items) == 5
    for q in out.items:
        assert q["question"].startswith("ประยุกต์ของ ") and len(q["choices"]) == 5
        assert q["base"]["question"] == q["question"][len("ประยุกต์ของ "):]
        assert len(q["base"]["choices"]) == 5 and q["sourceChunk"] in (1, 2, 3)
        assert q["sourcePages"].startswith("หน้า ")
    p = ai.converts[0]
    assert CP.LEVEL["hard"] in p and "มีตัวเลือก 5 ตัว" in p and '"answer":"ก|ข|ค|ง|จ"' in p
    assert "sourceChunk" not in p and "sourcePages" not in p
    refs = re.findall(r"เนื้อหาอ้างอิง:\n(.*?)(?=\n\[ข้อ \d+\]|\Z)", p, re.S)
    assert len(refs) == 5 and all(r.startswith("[หน้า") and len(r) <= A.REF_LIMIT + 1 for r in refs)
    # ข้อปกติ (ต้นฉบับ) ใช้ระดับเดียวกับที่ผู้ใช้เลือก
    gen_prompt = ai.prompts("mcq")[0]
    assert "ตัวเลือก 5 ตัวเลือกพอดี" in gen_prompt


def test_batches_of_eight(env):
    db, ai = env
    doc = _make_doc()
    out = A.generate(_ainp(doc, count=10))
    assert len(out.items) == 10
    assert sorted(len(AppliedAI._blocks(p.split("ข้อที่ต้องแปลง:\n", 1)[1])) for p in ai.converts) == [2, 8]


def test_cannot_apply_uses_spares_not_new_generation(env):
    db, ai = env
    doc = _make_doc()
    ai.cannot = {0: {1, 2}}
    out = A.generate(_ainp(doc, count=5))
    assert len(out.items) == 5 and len(ai.converts) == 2
    assert ai.count("mcq") == 3                          # ออกข้อปกติรอบเดียว (3 ก้อน)
    bases = [q["base"]["question"] for q in out.items]
    assert len(set(bases)) == 5


def test_spares_used_up_then_one_more_normal_round(env):
    db, ai = env
    doc = _make_doc()
    ai.cap = {1: 1, 7: 1, 15: 1}                          # ไม่มีข้อเกิน = ไม่มีข้อสำรอง
    ai.cannot = {0: {1}}
    out = A.generate(_ainp(doc, count=3))
    assert len(out.items) == 3
    assert ai.count("mcq") == 4                          # รอบหลัก 3 ก้อน + ออกเพิ่ม 1
    tried = re.search(r"คำถามเดิม: (.*)", ai.converts[0]).group(1)
    assert f"- ถาม: {tried}" in ai.prompts("mcq")[-1]    # ข้อที่ลองแล้วอยู่ในรายการกันซ้ำ


def test_nothing_converts_returns_empty_and_stops(env):
    db, ai = env
    doc = _make_doc()
    ai.cannot_all = True
    out = A.generate(_ainp(doc, count=3))
    assert out.items == [] and len(ai.converts) == A.MAX_CONVERT_ROUNDS


# ---------------------------------------------------------------- ถูก/ผิดประยุกต์

def test_applied_tf_half_true_half_false(env):
    db, ai = env
    doc = _make_doc()
    out = A.generate(_ainp(doc, type="tf", count=6))
    assert len(out.items) == 6
    assert Counter(q["answer"] for q in out.items) == {"true": 3, "false": 3}
    for q in out.items:
        assert q["type"] == "tf" and q["choices"] is None and q["explain"] == "เพราะ"
        assert len(q["base"]["choices"]) == 4            # ต้นฉบับเป็นปรนัยปกติ 4 ตัวเลือก
        used = q["question"].split(" ใช้ ", 1)[1]
        assert used.startswith("ใหม่ ")
    assert "ใช้ตัวเลือกที่ถูก" in ai.tfs[0] and "ใช้ตัวลวง" in ai.tfs[0]


def test_tf_wrong_side_is_dropped_and_replaced(env):
    db, ai = env
    doc = _make_doc()
    ai.tf_wrong = {0: {1, 2}}
    out = A.generate(_ainp(doc, type="tf", count=4))
    assert len(out.items) == 4 and len(ai.tfs) == 2
    assert Counter(q["answer"] for q in out.items) == {"true": 2, "false": 2}


# ---------------------------------------------------------------- ต่อกับงานจริง (doc_quiz)

def test_full_applied_job_stores_base_but_hides_it(env):
    db, ai = env
    doc = _make_doc()
    view, job_id, req = dq.start(UID, doc, {"type": "mcq", "mode": "applied", "count": 4})
    dq.run(UID, doc, job_id, req)
    out = dq.get(UID, doc)
    assert out["job"]["status"] == "done" and out["job"]["added"] == 4
    assert all(q["mode"] == "applied" and "base" not in q for q in out["questions"])
    stored = db.collection("users").document(UID).collection("documents").document(doc) \
        .collection("slots").document("quiz").get().to_dict()["questions"]
    assert all(s["base"] and s["base"]["question"] for s in stored)
    assert {s["answer"] for s in stored} != {"ก"} or len(stored) < 3    # สลับแล้ว
    # กดขอเพิ่ม: ข้อปกติรอบใหม่กันซ้ำด้วยข้อต้นฉบับ
    view, job_id, req = dq.start(UID, doc, {"type": "mcq", "mode": "applied", "count": 2})
    dq.run(UID, doc, job_id, req)
    last_gen = ai.prompts("mcq")[-1]
    assert all(f"- ถาม: {s['base']['question']}" in last_gen for s in stored)
