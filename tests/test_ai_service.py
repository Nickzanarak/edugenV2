"""ด่าน temperature ใน shared/ai_service.py

Luna (gpt-6-luna) รับ temperature ได้แค่ค่าเริ่มต้น 1 ส่งค่าอื่นจะโดนปฏิเสธ (error 400)
แต่ทุกจุดในแอปตั้ง 0–0.3 ไว้ ด่านนี้จึงตัด temperature ทิ้งเฉพาะรุ่นที่ไม่รับ
"""
import pytest

from app.shared import ai_service


class FakeCompletions:
    """แทนตัวเรียก OpenAI จริง: จดว่าได้รับค่าอะไรมาบ้าง ไม่ยิงจริง"""

    def __init__(self):
        self.received = None

    def create(self, **kwargs):
        self.received = kwargs
        return "ok"


@pytest.fixture
def fake(monkeypatch):
    comp = FakeCompletions()
    raw = type("Raw", (), {})()
    raw.chat = type("Chat", (), {})()
    raw.chat.completions = comp
    monkeypatch.setattr(ai_service, "_raw_client", raw)
    return comp


def _call(model, **extra):
    return ai_service.client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "สวัสดี"}],
        **extra,
    )


@pytest.mark.parametrize("model", ["gpt-6-luna", "gpt-5.6-luna", "GPT-6-LUNA"])
def test_luna_drops_temperature(fake, model):
    _call(model, temperature=0.2, response_format={"type": "json_object"})
    assert "temperature" not in fake.received
    # ค่าอื่นต้องส่งต่อครบเหมือนเดิม
    assert fake.received["model"] == model
    assert fake.received["response_format"] == {"type": "json_object"}
    assert fake.received["messages"][0]["content"] == "สวัสดี"


@pytest.mark.parametrize("model", ["gpt-5.4-mini", "gpt-4o-mini"])
def test_other_models_keep_temperature(fake, model):
    _call(model, temperature=0.15)
    assert fake.received["temperature"] == 0.15


def test_no_temperature_given_is_fine(fake):
    _call("gpt-6-luna")
    assert "temperature" not in fake.received


def test_returns_the_real_answer(fake):
    assert _call("gpt-6-luna", temperature=0) == "ok"


def test_accepts_temperature_rule():
    assert ai_service.accepts_temperature("gpt-5.4-mini") is True
    assert ai_service.accepts_temperature("gpt-6-luna") is False


# ---------- create_once: เรียก 1 ครั้ง ตั้งเวลารอเอง ไม่ให้ไลบรารีลองซ้ำเอง (งานสรุปแบบใหม่ รอบ ค) ----------

class FakeRawWithOptions:
    def __init__(self):
        self.options = None
        self.comp = FakeCompletions()

    def with_options(self, **kw):
        self.options = kw
        raw = type("Raw", (), {})()
        raw.chat = type("Chat", (), {})()
        raw.chat.completions = self.comp
        return raw


@pytest.fixture
def fake_opts(monkeypatch):
    raw = FakeRawWithOptions()
    monkeypatch.setattr(ai_service, "_raw_client", raw)
    return raw


def test_create_once_sets_timeout_and_no_library_retry(fake_opts):
    out = ai_service.create_once(timeout=150, model="gpt-5.4-mini",
                                 messages=[{"role": "user", "content": "x"}], temperature=0.15)
    assert out == "ok"
    assert fake_opts.options == {"timeout": 150, "max_retries": 0}
    assert fake_opts.comp.received["temperature"] == 0.15


def test_create_once_drops_temperature_for_luna(fake_opts):
    ai_service.create_once(timeout=150, model="gpt-6-luna",
                           messages=[{"role": "user", "content": "x"}], temperature=0.15)
    assert "temperature" not in fake_opts.comp.received
    assert fake_opts.comp.received["model"] == "gpt-6-luna"
