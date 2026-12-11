"""ตรึง prompt ของทางเดิม /qa (รอบ จ) — ทางเดิมต้องส่งข้อความให้ AI เหมือนก่อนรอบ จ ทุกตัวอักษร

ค่า md5 ด้านล่างถ่ายจากโค้ดก่อนแก้ (commit f065936) · ถ้าเทสต์นี้พัง = prompt ทางเดิมเปลี่ยน
"""
import hashlib
from types import SimpleNamespace

import app.qa.qa_service as qs


class _Capture:
    def __init__(self, reply):
        self.prompts = []
        self.reply = reply
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.prompts.append(kw["messages"][-1]["content"])
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply))])


def _md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()


INDEX = "[ก้อน 1] (หน้า 1-2) อาหารหลัก 5 หมู่...\n\n[ก้อน 2] (หน้า 3-4) การออกกำลังกาย..."
CHUNK = "[หน้า 1]\nอาหารหลัก 5 หมู่ ได้แก่ โปรตีน\n\n[หน้า 2]\nคาร์โบไฮเดรต"


def test_old_pick_prompt_unchanged(monkeypatch):
    cap = _Capture("2")
    monkeypatch.setattr(qs, "client", cap)
    assert qs.QAService._pick_chunks(INDEX, "ควรออกกำลังกายกี่นาที", 2) == [2]
    assert _md5(cap.prompts[0]) == PICK_MD5


def test_old_answer_prompt_unchanged(monkeypatch):
    cap = _Capture("โปรตีน\n[หน้าอ้างอิง: 1]")
    monkeypatch.setattr(qs, "client", cap)
    monkeypatch.setattr(qs, "build_chunks", lambda ctx: [CHUNK])
    out = qs.QAService.answer(CHUNK, "อาหารหลักมีอะไร")
    assert out == {"answer": "โปรตีน", "source": "หน้า 1"}
    assert _md5(cap.prompts[0]) == ANSWER_MD5


PICK_MD5 = "a651fb8732f30fd7a87ddd2e9fcf563e"
ANSWER_MD5 = "eebe488b84cfb6f3a4eee5ed6a06247f"
