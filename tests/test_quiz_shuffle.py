"""เทสต์สลับตัวเลือกที่หลังบ้าน (app/quiz/shuffle.py · รอบ ง)

ย้ายมาจากหน้าเว็บ (shuffleAndRemapBatch) · สิ่งที่ต้องจริงเสมอ: หลังสลับ เฉลยยังชี้ข้อความเดิมที่ถูก
"""
import random

from app.quiz import shuffle as S


def _mcq(i, n=4, ans="ก"):
    return {"type": "mcq", "question": f"ข้อ {i}", "choices": [f"ตัวเลือก {i}-{k}" for k in range(n)],
            "answer": ans, "explain": "เพราะ"}


def test_shuffle_keeps_correct_text_for_every_question():
    items = [_mcq(i, n=4 + i % 3, ans=S.LETTERS[i % 4]) for i in range(40)]
    before = {q["question"]: S.correct_text(q) for q in items}
    for seed in range(20):
        out = S.shuffle_batch(items, random.Random(seed))
        assert sorted(q["question"] for q in out) == sorted(before)
        for q in out:
            assert S.correct_text(q) == before[q["question"]]
            assert q["answer"] in S.LETTERS[:len(q["choices"])]


def test_shuffle_really_moves_answers_and_order():
    items = [_mcq(i) for i in range(30)]          # เฉลย ก ทุกข้อ
    out = S.shuffle_batch(items, random.Random(1))
    assert {q["answer"] for q in out} != {"ก"}
    assert [q["question"] for q in out] != [q["question"] for q in items]


def test_shuffle_does_not_touch_input_or_tf():
    items = [_mcq(0), {"type": "tf", "question": "จริงไหม", "choices": None, "answer": "true", "explain": ""}]
    copy = [dict(q, choices=list(q["choices"]) if q["choices"] else None) for q in items]
    out = S.shuffle_batch(items, random.Random(3))
    assert items == copy
    tf = next(q for q in out if q["type"] == "tf")
    assert tf["answer"] == "true" and tf["choices"] is None


def test_clean_strips_labels_and_checks_answer():
    q = S.clean({"type": "MCQ", "question": " ถาม ", "choices": ["ก) หนึ่ง", "ข. สอง", "ค)สาม", "ง ) สี่"],
                 "answer": "ข", "explain": "อธิบาย"})
    assert q == {"type": "mcq", "question": "ถาม", "explain": "อธิบาย",
                 "choices": ["หนึ่ง", "สอง", "สาม", "สี่"], "answer": "ข"}
    assert S.clean({**q, "answer": "จ"}) is None                # เฉลยเกินจำนวนตัวเลือก
    assert S.clean({**q, "choices": ["ก", "ก", "ข", "ค"]}) is None   # ตัวเลือกซ้ำ
    assert S.clean({**q, "question": ""}) is None


def test_clean_tf_answers():
    for raw, want in (("true", "true"), ("False", "false"), ("จริง", "true"), ("เท็จ", "false")):
        assert S.clean({"type": "tf", "question": "ถาม", "answer": raw})["answer"] == want
    assert S.clean({"type": "tf", "question": "ถาม", "answer": "ไม่แน่ใจ"}) is None
