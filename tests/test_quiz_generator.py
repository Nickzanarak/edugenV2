"""เทสต์ตัวออกข้อสอบโหมดปกติแบบใหม่ (app/quiz/generator.py · รอบ ง2)
Firestore ปลอม · AI ปลอม · ไม่เสียเงิน

กติกา (ไฟล์ไอเดีย 03):
- แบ่งข้อให้ก้อน: ข้อพอแบ่งเท่ากัน เศษไปก้อนห่างกัน · ข้อไม่พอเลือกก้อนที่ใช้น้อยแบบเว้นระยะ
- ส่งทั้งก้อน · หัวข้อคำใบ้รายก้อน (ดึงครั้งเดียว เก็บในกล่อง เลือกเว้นระยะ)
- เก็บตกจากหลายก้อน 3 รอบ ไม่กลับไปก้อนที่เพิ่งได้ไม่ครบ · AI ล่มลองใหม่ 1 ครั้ง
- กันซ้ำด้วยข้อเก่าทุกข้อของเอกสาร · ที่มาของข้อไม่เข้า prompt · ก้อนทางสำรองเติมบรรทัดกระจาย
"""
import hashlib
import json
import os
import re
import time
import types
from collections import Counter

import pytest

import app.chunking.topic_chunker as tc
import app.db.documents as dd
import app.jobs.job_service as js
import app.quiz.doc_quiz as dq
import app.quiz.generator as G
from app.quiz import shuffle as S
from app.quiz.models import GenInput, QuizRequest
from app.quiz.quiz_service import QuizService as Q
from tests.fake_firestore import FakeFirestore, fake_transactional

UID = "test-user"
SNAPSHOT = os.path.join(os.path.dirname(os.path.dirname(__file__)), "tools", "prompt_snapshot.json")


# ---------------------------------------------------------------- กติกาเลือก

def test_split_quota_examples_from_owner():
    nos5 = [1, 2, 3, 4, 5]
    assert G.split_quota(nos5, 15, Counter()) == {1: 3, 2: 3, 3: 3, 4: 3, 5: 3}
    assert G.split_quota(nos5, 13, Counter()) == {1: 3, 2: 2, 3: 3, 4: 2, 5: 3}
    assert G.split_quota(nos5, 3, Counter()) == {1: 1, 3: 1, 5: 1}
    assert G.split_quota(nos5, 2, Counter({1: 1, 3: 1, 5: 1})) == {2: 1, 4: 1}


def test_fifteen_chunks_five_at_a_time_covers_all():
    nos = list(range(1, 16))
    usage = Counter()
    rounds = []
    for _ in range(3):
        picked = sorted(G.split_quota(nos, 5, usage))
        rounds.append(picked)
        usage.update(picked)
    assert rounds == [[2, 5, 8, 11, 14], [3, 6, 9, 12, 15], [1, 4, 7, 10, 13]]


def test_pick_hints_spaced_then_cycle():
    chosen, used = G.pick_hints(10, set(), 2)
    assert chosen == [2, 7] and used == [2, 7]
    chosen, used = G.pick_hints(4, {0, 1, 2}, 3)        # เหลือ 1 ยังไม่ใช้ → เอาตัวนั้น + วนใหม่ 2
    assert 3 in chosen and len(chosen) == 3 and len(used) == 2 and 3 not in used


def test_answer_text_like_old_front_end():
    mcq = {"type": "mcq", "question": "q", "choices": ["หนึ่ง", "สอง"], "answer": "ข"}
    tf = {"type": "tf", "question": "q", "choices": None, "answer": "false", "explain": "เพราะ"}
    assert G.answer_text(mcq) == "สอง"
    assert G.answer_text(tf) == "เท็จ (เพราะ)"
    assert G.answer_text({**tf, "answer": "true", "explain": ""}) == "จริง"


# ---------------------------------------------------------------- AI ปลอม

def _resp(content):
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content))],
                                 usage=None)


def _uniq(i):
    return hashlib.md5(str(i).encode()).hexdigest() * 2


class FakeAI:
    """ตอบตามชนิด prompt · ระบุก้อนจากป้าย [หน้า N] ในเนื้อหา

    cap[หน้าแรกของก้อน] = ให้ได้สูงสุดกี่ข้อต่อครั้ง · fail[หน้าแรก] = จำนวนครั้งที่จะล่ม (-1 = ล่มตลอด)
    """

    def __init__(self):
        self.calls = []       # [(kind, first_page, prompt)]
        self.cap = {}
        self.fail = {}
        self.n = 0

    def __call__(self, **kw):
        prompt = kw["messages"][-1]["content"]
        body = prompt.split("เนื้อหา:\n", 1)[-1]
        pages = [int(x) for x in re.findall(r"\[หน้า (\d+)\]", body)]
        first = min(pages) if pages else 0
        if "สกัดหัวข้อ" in prompt:
            kind = "topics"
        elif "สร้างข้อสอบปรนัย" in prompt:
            kind = "mcq"
        else:
            kind = "tf"
        self.calls.append((kind, first, prompt))
        left = self.fail.get(first, 0)
        if left:
            self.fail[first] = left - 1 if left > 0 else -1
            raise TimeoutError("AI ปลอมล่ม")
        if kind == "topics":
            return _resp(json.dumps({"topics": [f"หัวข้อ {first}-{i}" for i in range(10)]}, ensure_ascii=False))
        n = int(re.search(r"(\d+) ข้อ", prompt).group(1))
        n = min(n, self.cap.get(first, n))
        qs = []
        for _ in range(n):
            self.n += 1
            if kind == "mcq":
                cc = int(re.search(r"ตัวเลือก (\d) ตัวเลือกพอดี", prompt).group(1))
                qs.append({"question": _uniq(self.n),
                           "choices": [f"{S.LETTERS[j]}) ตัวเลือก {self.n}-{j}" for j in range(cc)],
                           "answer": "ก", "explain": "อธิบาย", "topic": "x"})
            else:
                qs.append({"question": _uniq(self.n), "answer": "true", "explain": "อธิบาย"})
        return _resp(json.dumps({"questions": qs}, ensure_ascii=False))

    def count(self, kind):
        return sum(1 for k, _, _ in self.calls if k == kind)

    def firsts(self, kind):
        return [f for k, f, _ in self.calls if k == kind]

    def prompts(self, kind=None):
        return [p for k, _, p in self.calls if kind is None or k == kind]


# ---------------------------------------------------------------- เอกสารทดสอบ

def _pdf_text(n_pages, chars_per_page=1200):
    return "\n\n".join(f"[หน้า {i}]\n" + (f"p{i} " + "ก" * chars_per_page)[:chars_per_page]
                       for i in range(1, n_pages + 1))


def _make_doc(n_pages=20, raw="1-6, 7-14, 15-20", chars_per_page=1200, source_type="pdf"):
    text = _pdf_text(n_pages, chars_per_page)
    plan = tc.plan_chunks(text, source_type, ask_ai=lambda p: raw)
    rec = dd.build_records(file_name="เล่ม.pdf", source_type=source_type, text=text, plan=plan)
    return dd.create_document(UID, rec)


@pytest.fixture
def env(monkeypatch):
    db = FakeFirestore()
    ai = FakeAI()
    monkeypatch.setattr(dd, "_get_db", lambda: db)
    monkeypatch.setattr(js, "_transactional", fake_transactional)
    monkeypatch.setattr(G, "_create", ai)
    return db, ai


def _inp(doc, existing=None, deadline=None, **req):
    r = {"type": "mcq", "mode": "source", "difficulty": "medium", "choices": 4, "count": 5, **req}
    cover = dd.get_cover(UID, doc)
    boxes = dd.read_chunks(UID, doc, cover=cover)
    steps = []
    return GenInput(req=QuizRequest(**r), cover=cover, boxes=boxes, existing=existing or [],
                    save_topics=lambda no, t: dd.save_chunk_topics(UID, doc, no, t),
                    step=steps.append, deadline=deadline or time.monotonic() + 600)


def _boxes(db, doc):
    return [s.to_dict() for s in db.collection("users").document(UID).collection("documents")
            .document(doc).collection("chunks").stream()]


# ---------------------------------------------------------------- ออกข้อ

def test_quota_split_and_sources(env):
    db, ai = env
    doc = _make_doc()
    out = G.generate(_inp(doc, count=5))
    assert len(out.items) == 5
    assert Counter(q["sourceChunk"] for q in out.items) == {1: 2, 2: 1, 3: 2}   # 5 ÷ 3: เศษไปก้อน 1, 3
    assert {q["sourcePages"] for q in out.items} == {"หน้า 1-6", "หน้า 7-14", "หน้า 15-20"}
    q = out.items[0]
    assert q["choices"][0].startswith("ตัวเลือก") and q["answer"] == "ก" and "topic" not in q
    for p in ai.prompts():
        assert "sourceChunk" not in p and "sourcePages" not in p and "หน้า 1-6" not in p


def test_whole_chunk_is_sent_not_cut_at_30k(env):
    db, ai = env
    doc = _make_doc(n_pages=40, raw="1-40", chars_per_page=1500)       # ก้อนเดียว ~60,000 ตัวอักษร
    box = dd.read_chunks(UID, doc)[0]
    assert len(box["text"]) > 50_000
    G.generate(_inp(doc, count=3))
    for p in ai.prompts():
        assert box["text"].strip() in p


def test_topics_extracted_once_per_chunk_and_stored(env):
    db, ai = env
    doc = _make_doc()
    G.generate(_inp(doc, count=3))
    assert ai.count("topics") == 3
    boxes = _boxes(db, doc)
    assert all(b["topics"]["items"][0].startswith("หัวข้อ") for b in boxes)
    assert all(b["topics"]["used"] for b in boxes)
    G.generate(_inp(doc, count=3))                      # ครั้งต่อไปไม่ดึงซ้ำ
    assert ai.count("topics") == 3


def test_hints_come_from_own_chunk_spaced(env):
    db, ai = env
    doc = _make_doc()
    G.generate(_inp(doc, count=6))                      # ก้อนละ 2 ข้อ
    for p in ai.prompts("mcq"):
        first = int(re.search(r"\[หน้า (\d+)\]", p.split("เนื้อหา:\n", 1)[1]).group(1))
        hints = re.findall(r"- (หัวข้อ \d+-\d+)", p)
        assert hints == [f"หัวข้อ {first}-2", f"หัวข้อ {first}-7"]     # 10 หัวข้อ ขอ 2 → ที่ 3 กับ 8


def test_exclude_has_every_old_question_with_answer_text(env):
    db, ai = env
    doc = _make_doc()
    existing = [
        {"qid": "a", "type": "mcq", "question": "ข้อเก่าปรนัย", "choices": ["หนึ่ง", "สอง", "สาม", "สี่"],
         "answer": "ค", "explain": "", "sourceChunk": 1, "base": None},
        {"qid": "b", "type": "tf", "question": "ข้อเก่าถูกผิด", "choices": None, "answer": "false",
         "explain": "เพราะไม่ใช่", "sourceChunk": 2,
         "base": {"question": "ข้อต้นฉบับ", "choices": ["x", "y", "z", "w"], "answer": "ข"}},
    ]
    G.generate(_inp(doc, existing=existing, count=3))
    p = ai.prompts("mcq")[0]
    assert "- ถาม: ข้อเก่าปรนัย\n  ตอบ: สาม" in p
    assert "- ถาม: ข้อเก่าถูกผิด\n  ตอบ: เท็จ (เพราะไม่ใช่)" in p
    assert "- ถาม: ข้อต้นฉบับ\n  ตอบ: y" in p


def test_less_used_chunks_first_on_more(env):
    db, ai = env
    doc = _make_doc()
    old = [{"question": f"เก่า{i}", "type": "mcq", "choices": ["a", "b", "c", "d"], "answer": "ก",
            "sourceChunk": no} for i, no in enumerate([1, 3])]
    out = G.generate(_inp(doc, existing=old, count=1))
    assert [q["sourceChunk"] for q in out.items] == [2]


def test_ai_failure_retried_once(env):
    db, ai = env
    doc = _make_doc()
    ai.fail[7] = 1                                       # ก้อน 2 ล่มครั้งเดียว
    out = G.generate(_inp(doc, count=3))
    assert len(out.items) == 3 and out.ai_errors == 1
    assert Counter(q["sourceChunk"] for q in out.items) == {1: 1, 2: 1, 3: 1}


def test_topup_from_other_chunks_not_the_short_one(env):
    db, ai = env
    doc = _make_doc()
    ai.fail[7] = -1                                      # ก้อน 2 ล่มตลอด
    out = G.generate(_inp(doc, count=6))
    assert len(out.items) == 6
    assert Counter(q["sourceChunk"] for q in out.items) == {1: 3, 3: 3}
    gen_calls = ai.firsts("mcq")
    assert gen_calls.count(7) == 2                       # ครั้งแรก + ลองใหม่ 1 ครั้ง แล้วไม่กลับไปอีก


def test_short_everywhere_returns_what_we_have(env):
    db, ai = env
    doc = _make_doc()
    ai.cap = {1: 0, 7: 0, 15: 1}                         # ทั้งเล่มเหลือให้ถามแค่ 1 ข้อต่อครั้ง
    out = G.generate(_inp(doc, count=6))
    assert 1 <= len(out.items) < 6
    assert ai.count("mcq") <= 3 * 3 + 3                  # รอบหลัก 3 ก้อน × 3 + เก็บตก ≤ 3 รอบ


def test_single_chunk_tries_six_times(env):
    db, ai = env
    doc = _make_doc(n_pages=6, raw="1-6")
    ai.cap = {1: 1}
    out = G.generate(_inp(doc, count=10))
    assert len(out.items) == 6 and ai.count("mcq") == 6


def test_deadline_stops_new_ai_calls(env):
    db, ai = env
    doc = _make_doc()
    out = G.generate(_inp(doc, count=5, deadline=time.monotonic() - 1))
    assert out.items == [] and ai.calls == []


def test_tf_generation(env):
    db, ai = env
    doc = _make_doc()
    out = G.generate(_inp(doc, type="tf", count=4))
    assert len(out.items) == 4 and all(q["answer"] == "true" and q["choices"] is None for q in out.items)


def test_spread_line_only_for_fallback_chunks(env, monkeypatch):
    db, ai = env
    doc = _make_doc()
    G.generate(_inp(doc, count=3))
    assert all(G.SPREAD_LINE not in p for p in ai.prompts("mcq"))
    inp = _inp(doc, count=3)
    inp.cover["chunking"]["method"] = "fallback"
    G.generate(inp)
    assert all(f"- {G.SPREAD_LINE}\n" in p for p in ai.prompts("mcq")[-3:])


# ---------------------------------------------------------------- prompt เดิมทุกตัวอักษร

def test_new_path_prompt_equals_old_snapshot():
    """ทางใหม่ (ส่งทั้งก้อน ไม่มีบรรทัดกระจาย) กับเนื้อหาสั้น = prompt เดิมทุกตัวอักษร"""
    import tools.check_prompt as cp
    saved = json.load(open(SNAPSHOT, encoding="utf-8"))
    box = {}

    def capture(**kw):
        box["p"] = kw["messages"][0]["content"]
        raise RuntimeError("stop")

    for diff in ("easy", "medium", "hard"):
        for qtype in ("mcq", "tf"):
            with pytest.raises(RuntimeError):
                if qtype == "mcq":
                    Q._gen_mcq_once(cp.CTX, 5, cp.EXCLUDE, cp.TOPICS, diff, 4, "source",
                                    whole=True, spread="", create=capture)
                else:
                    Q._gen_tf_once(cp.CTX, 5, cp.EXCLUDE, cp.TOPICS, diff, "source",
                                   whole=True, spread="", create=capture)
            assert box["p"] == saved[f"{qtype}-{diff}"]


def test_topics_prompt_same_text_as_old(monkeypatch):
    import app.quiz.quiz_service as qs
    box = {}

    def capture(**kw):
        box["p"] = kw["messages"][0]["content"]
        raise RuntimeError("stop")

    monkeypatch.setattr(qs, "client", types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=capture))))
    with pytest.raises(Exception):
        Q.extract_topics("เนื้อหาสั้น ๆ")
    assert box["p"] == Q.topics_prompt("เนื้อหาสั้น ๆ")


# ---------------------------------------------------------------- ต่อกับงานจริง (doc_quiz)

def test_full_job_with_real_generator(env):
    db, ai = env
    doc = _make_doc()
    view, job_id, req = dq.start(UID, doc, {"type": "mcq", "count": 10, "choices": 5})
    dq.run(UID, doc, job_id, req)
    out = dq.get(UID, doc)
    assert out["job"]["status"] == "done" and out["job"]["added"] == 10
    stored = db.collection("users").document(UID).collection("documents").document(doc) \
        .collection("slots").document("quiz").get().to_dict()["questions"]
    for s in stored:
        assert len(s["choices"]) == 5
        assert re.fullmatch(r"ตัวเลือก \d+-0", S.correct_text(s))   # ก่อนสลับเฉลยคือตัวแรกเสมอ
    assert {s["answer"] for s in stored} != {"ก"}
    # กดขอเพิ่ม: กันซ้ำด้วยข้อเดิม 10 ข้อ
    view, job_id, req = dq.start(UID, doc, {"type": "mcq", "count": 5, "choices": 5})
    dq.run(UID, doc, job_id, req)
    last = ai.prompts("mcq")[-1]
    assert all(f"- ถาม: {s['question']}\n  ตอบ: {S.correct_text(s)}" in last for s in stored)
    assert len(dq.get(UID, doc)["questions"]) == 15
