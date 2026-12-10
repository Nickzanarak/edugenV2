"""ทางเดิม /quiz/mcq, /quiz/tf โหมดปกติ หลังลบโหมดประยุกต์แบบเดิม (รอบ ง4) · AI ปลอม ไม่เสียเงิน"""
import hashlib
import json
import types

import pytest

import app.quiz.quiz_service as qs
from app.quiz.quiz_service import QuizService as Q


def _uniq(seed):
    """ข้อความที่ไม่คล้ายกันเลย (ตัวกรองข้อซ้ำ 0.80 จะไม่ตัดทิ้ง)"""
    return hashlib.md5(seed.encode()).hexdigest() * 2


class FakeClient:
    def __init__(self):
        self.prompts = []
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self.create))

    def create(self, **kw):
        prompt = kw["messages"][-1]["content"]
        k = len(self.prompts)
        self.prompts.append(prompt)
        if "ปรนัย" in prompt.split("\n", 2)[1]:
            qs_ = [{"type": "mcq", "question": _uniq(f"m{k}-{i}"),
                    "choices": [f"ก) ตอบ {k}-{i}-{j}" for j in range(4)], "answer": "ก", "explain": "เพราะ"}
                   for i in range(8)]
        else:
            qs_ = [{"type": "tf", "question": _uniq(f"t{k}-{i}"),
                    "answer": "true" if i % 2 else "false", "explain": "เพราะ"} for i in range(8)]
        msg = types.SimpleNamespace(content=json.dumps({"questions": qs_}, ensure_ascii=False))
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


@pytest.fixture
def ai(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(qs, "client", fake)
    return fake


def test_short_document_mcq_and_tf(ai):
    assert len(Q.generate_mcq("เนื้อหาสั้น ๆ เรื่องเซลล์", 3)) == 3
    assert len(Q.generate_tf("เนื้อหาสั้น ๆ เรื่องเซลล์", 4)) == 4
    assert len(ai.prompts) == 2


def test_long_document_spreads_over_chunks(ai, monkeypatch):
    monkeypatch.setattr(qs, "build_chunks", lambda ctx: ["ก้อนหนึ่ง", "ก้อนสอง", "ก้อนสาม"])
    out = Q.generate_mcq("เนื้อหายาว", 6, choices_count=4)
    assert len(out) == 6 and len(ai.prompts) == 3
    assert {p.rsplit("เนื้อหา:\n", 1)[1].strip() for p in ai.prompts} == {"ก้อนหนึ่ง", "ก้อนสอง", "ก้อนสาม"}


def test_old_applied_mode_is_refused_without_calling_ai(ai):
    with pytest.raises(qs.HTTPException) as e:
        Q.generate_tf("เนื้อหา", 3, mode="applied")
    assert e.value.status_code == 410 and ai.prompts == []
