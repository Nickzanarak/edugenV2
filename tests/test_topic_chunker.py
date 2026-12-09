"""เทสต์ตัวแบ่งก้อนแบบใหม่ (chunking/topic_chunker.py) · AI ปลอมทั้งหมด ไม่เสียเงิน"""
import types

import pytest

import app.chunking.topic_chunker as tc
from app.chunking import chunking as old


def _pdf_text(n_pages, chars_per_page=1200, skip=()):
    """ข้อความแบบที่ pdf_reader สร้าง: [หน้า N]\\nเนื้อหา คั่นด้วยบรรทัดว่าง"""
    parts = []
    for i in range(1, n_pages + 1):
        if i in skip:
            continue
        body = (f"p{i} " + "ก" * chars_per_page)[:chars_per_page]
        parts.append(f"[หน้า {i}]\n{body}")
    return "\n\n".join(parts)


class _AI:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


# ---------- 1. รายหน้า ----------

def test_labeled_pages_and_exact_slices():
    text = _pdf_text(3, 50)
    pages = tc.pages_from_labeled(text)
    assert [p.no for p in pages] == [1, 2, 3]
    assert text[pages[0].start:pages[2].end] == text      # ทั้งเล่ม = ตั้งแต่หน้าแรกถึงหน้าสุดท้าย
    assert text[pages[1].start:pages[1].end].startswith("[หน้า 2]\n")
    assert pages[1].body.startswith("p2 ")


def test_labeled_lead_text_goes_to_first_page():
    pages = tc.pages_from_labeled("คำนำ\n\n[หน้า 1]\nเนื้อหา\n\n[หน้า 2]\nต่อ")
    assert pages[0].start == 0 and pages[0].body.startswith("คำนำ")


def test_typed_pseudo_pages_at_paragraph_boundaries():
    para = "ข" * 600
    text = "\n\n".join([para] * 5)        # ย่อหน้าละ 600 → หน้าละ 2 ย่อหน้า (1,202 ตัวอักษร)
    pages = tc.pages_from_typed(text)
    assert [p.no for p in pages] == [1, 2, 3]
    assert all(p.end - p.start <= tc.PSEUDO_PAGE_CHARS for p in pages)
    assert text[pages[0].start:pages[-1].end] == text
    assert pages[0].body == para + "\n\n" + para


def test_typed_long_paragraph_cut_at_space():
    words = ["คำ" + str(i) for i in range(1000)]
    text = " ".join(words)                 # ย่อหน้าเดียวยาวราว 5,900 ตัวอักษร
    pages = tc.pages_from_typed(text)
    assert len(pages) >= 4
    for p in pages:
        assert p.end - p.start <= tc.PSEUDO_PAGE_CHARS
        assert not p.body.startswith(" ") and not p.body.endswith(" ")
    # ต่อกลับด้วยช่องว่างได้ข้อความเดิม (ตัดตรงช่องว่างจริง ไม่ตัดกลางคำ)
    assert " ".join(p.body for p in pages) == text


def test_typed_no_space_hard_cut():
    text = "ค" * 4000
    pages = tc.pages_from_typed(text)
    assert [p.end - p.start for p in pages] == [1500, 1500, 1000]


def test_typed_short_is_one_page():
    assert len(tc.pages_from_typed("สั้น ๆ")) == 1


# ---------- 2. prompt เดิมทุกตัวอักษร ----------

def test_prompt_identical_to_old_chunker(monkeypatch):
    text = _pdf_text(5, 300)
    seen = {}

    def fake_create(**kw):
        seen["prompt"] = kw["messages"][0]["content"]
        raise RuntimeError("stop")

    import app.shared.ai_service as ai
    monkeypatch.setattr(ai, "client", types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=fake_create))))
    old._TOPIC_CACHE.clear()
    assert old.detect_topic_groups(text) is None
    fake = _AI("1-5")
    tc.plan_chunks(text, "pdf", ask_ai=fake)
    assert fake.prompts[0] == seen["prompt"]


# ---------- 3. ซ่อมคำตอบ ----------

@pytest.mark.parametrize("raw,expect", [
    ("1-10, 15-20", [(1, 10), (11, 14), (15, 20)]),        # กลางข้าม = เรื่องใหม่
    ("3-10, 11-20", [(1, 2), (3, 10), (11, 20)]),          # หัวข้าม
    ("1-6, 7-15", [(1, 6), (7, 15), (16, 20)]),            # ท้ายข้าม
    ("10-1, 11-20", [(1, 10), (11, 20)]),                  # กลับด้าน
    ("0-5, 6-99", [(1, 5), (6, 20)]),                      # เกินขอบ
    ("1-8, 5-12, 13-20", [(1, 8), (9, 12), (13, 20)]),     # ซ้อน
    ("คำตอบคือ 1–10, 11-20 ครับ", [(1, 10), (11, 20)]),     # มีคำพูด / ขีดยาว
])
def test_parse_topic_ranges(raw, expect):
    assert tc.parse_topic_ranges(raw, list(range(1, 21))) == expect


def test_parse_drops_ranges_without_real_pages():
    pages = [1, 2, 3, 6, 7]   # หน้า 4–5 ว่างใน PDF จึงไม่มีป้าย
    assert tc.parse_topic_ranges("1-3, 6-7", pages) == [(1, 3), (6, 7)]
    assert tc.parse_topic_ranges("1-2, 5-7", pages) == [(1, 2), (3, 3), (6, 7)]


@pytest.mark.parametrize("raw", ["", "ไม่รู้", "5"])
def test_parse_unusable_returns_none(raw):
    assert tc.parse_topic_ranges(raw, [1, 2, 3]) is None


# ---------- 4. เรื่องจิ๋ว ----------

def test_tiny_cover_page_merges_into_next():
    text = _pdf_text(10, 1200).replace("p1 " + "ก" * 1197, "ปก")   # หน้า 1 = ปก สั้น
    pages = tc.pages_from_labeled(text)
    assert tc.merge_tiny_topics([(1, 1), (2, 5), (6, 10)], pages) == [(1, 5), (6, 10)]


def test_tiny_middle_merges_into_smaller_neighbour():
    pages = tc.pages_from_labeled(_pdf_text(10, 1200))
    # (1,1)=1200 ไม่จิ๋ว · ทำให้หน้า 4 สั้นด้วยการใช้ min_chars สูง: เรื่อง (4,4) จิ๋ว เพื่อนซ้าย 3 หน้า ขวา 6 หน้า
    out = tc.merge_tiny_topics([(1, 3), (4, 4), (5, 10)], pages, min_chars=1500)
    assert out == [(1, 4), (5, 10)]


def test_single_topic_never_merged_away():
    pages = tc.pages_from_labeled(_pdf_text(3, 10))
    assert tc.merge_tiny_topics([(1, 3)], pages) == [(1, 3)]


# ---------- 5. จัดลงก้อน ----------

def test_bundle_up_to_15_is_one_each():
    g = [(i, i) for i in range(1, 16)]
    assert tc.bundle_topics(g) == [[x] for x in g]


def test_bundle_17_topics_first_two_get_two():
    g = [(i, i) for i in range(1, 18)]
    b = tc.bundle_topics(g)
    assert len(b) == 15
    assert [len(x) for x in b] == [2, 2] + [1] * 13
    assert b[0] == [(1, 1), (2, 2)] and b[1] == [(3, 3), (4, 4)]


def test_bundle_40_topics():
    b = tc.bundle_topics([(i, i) for i in range(1, 41)])
    assert [len(x) for x in b] == [3] * 10 + [2] * 5


# ---------- 6. ทางสำรอง ----------

def test_fallback_300_rule():
    def pages(n):
        return tc.pages_from_labeled(_pdf_text(n, 5))
    assert tc.fallback_groups(pages(300)) == [(1, 300)]
    assert tc.fallback_groups(pages(301)) == [(1, 151), (152, 301)]
    assert tc.fallback_groups(pages(650)) == [(1, 217), (218, 434), (435, 650)]


# ---------- รวมทุกขั้น ----------

def test_plan_topic_path():
    text = _pdf_text(20)
    fake = _AI("1-6, 7-14, 15-20")
    plan = tc.plan_chunks(text, "pdf", ask_ai=fake)
    assert plan.method == "topic" and plan.ai_raw == "1-6, 7-14, 15-20"
    assert plan.groups == [(1, 6), (7, 14), (15, 20)]
    assert [(c.no, c.start, c.end) for c in plan.chunks] == [(1, 1, 6), (2, 7, 14), (3, 15, 20)]
    assert plan.chunks[1].groups == [(7, 14)]
    assert plan.chunks[1].text.startswith("[หน้า 7]\n") and plan.chunks[1].text.endswith("ก")
    # ต่อก้อนกลับด้วยบรรทัดว่าง = เนื้อหาเต็มเดิม (ไม่มีหน้าหาย ไม่มีหน้าซ้ำ)
    assert "\n\n".join(c.text for c in plan.chunks) == text
    assert plan.ai_attempts == 1 and plan.page_count == 20


def test_plan_gap_page_not_lost():
    text = _pdf_text(20)
    plan = tc.plan_chunks(text, "pdf", ask_ai=_AI("1-10, 15-20"))
    assert plan.groups == [(1, 10), (11, 14), (15, 20)]
    assert "\n\n".join(c.text for c in plan.chunks) == text


def test_plan_retry_once_after_error():
    fake = _AI(RuntimeError("timeout"), "1-10, 11-20")
    plan = tc.plan_chunks(_pdf_text(20), "pdf", ask_ai=fake)
    assert plan.method == "topic" and plan.ai_attempts == 2


def test_plan_retry_once_after_unparseable():
    fake = _AI("ขอโทษครับ", "1-20")
    plan = tc.plan_chunks(_pdf_text(20), "pdf", ask_ai=fake)
    assert plan.method == "topic" and plan.groups == [(1, 20)]


def test_plan_fallback_after_two_failures():
    fake = _AI(RuntimeError("a"), "ไม่รู้")
    plan = tc.plan_chunks(_pdf_text(20), "pdf", ask_ai=fake)
    assert plan.method == "fallback" and plan.ai_attempts == 2
    assert plan.ai_raw == "ไม่รู้"
    assert [(c.start, c.end) for c in plan.chunks] == [(1, 20)]
    assert plan.groups == [(1, 20)]


def test_plan_under_3_pages_no_ai():
    fake = _AI()
    plan = tc.plan_chunks(_pdf_text(2), "pdf", ask_ai=fake)
    assert plan.method == "fallback" and fake.prompts == [] and plan.ai_raw == ""
    assert len(plan.chunks) == 1


def test_plan_more_than_15_topics_bundled():
    text = _pdf_text(40)
    raw = ", ".join(f"{i}-{i}" for i in range(1, 41))
    plan = tc.plan_chunks(text, "pdf", ask_ai=_AI(raw))
    assert len(plan.groups) == 40 and len(plan.chunks) == 15
    assert plan.chunks[0].groups == [(1, 1), (2, 2), (3, 3)]
    assert "\n\n".join(c.text for c in plan.chunks) == text


def test_plan_typed_text_has_no_labels():
    text = "\n\n".join(f"ย่อหน้า {i} " + "ง" * 700 for i in range(10))
    fake = _AI("1-2, 3-5")
    plan = tc.plan_chunks(text, "text", ask_ai=fake)
    assert "[หน้า" not in "".join(c.text for c in plan.chunks)
    assert plan.page_count == 5
    assert "หน้า 1: ย่อหน้า 0" in fake.prompts[0]
    assert plan.chunks[0].text == text[:plan.chunks[0].text.__len__()]
    assert "\n\n".join(c.text for c in plan.chunks) == text


def test_plan_empty_text_raises():
    with pytest.raises(ValueError):
        tc.plan_chunks("   ", "text", ask_ai=_AI())


# ---------- 7. ตัวกันพัง ----------

def test_guard_halves_big_chunk_until_under_limit():
    text = _pdf_text(16, 1000)        # 1 ก้อน ราว 16,000 ตัวอักษร
    # เพดานเล็กปลอม 2,000 โทเคน ≈ 4,300 ตัวอักษร → ต้องผ่าเป็น 4 ก้อน ก้อนละ 4 หน้า
    plan = tc.plan_chunks(text, "pdf", ask_ai=_AI("1-16"), token_limit=2000)
    assert [(c.start, c.end) for c in plan.chunks] == [(1, 4), (5, 8), (9, 12), (13, 16)]
    assert all(tc.estimate_tokens(len(c.text)) <= 2000 for c in plan.chunks)
    assert [c.no for c in plan.chunks] == [1, 2, 3, 4]
    assert plan.groups == [(1, 16)]                       # ช่วงเรื่องบนปกไม่เปลี่ยน
    assert plan.chunks[1].groups == [(5, 8)]              # เรื่องที่โดนผ่า ตัดตามก้อน
    assert "\n\n".join(c.text for c in plan.chunks) == text


def test_guard_can_exceed_15_chunks():
    text = _pdf_text(40, 1000)
    raw = ", ".join(f"{i}-{i}" for i in range(1, 41))
    plan = tc.plan_chunks(text, "pdf", ask_ai=_AI(raw), token_limit=600)   # ≈ 1,290 ตัวอักษร = 1 หน้า
    assert len(plan.chunks) == 40


def test_guard_single_page_left_alone():
    plan = tc.plan_chunks(_pdf_text(1, 5000), "pdf", ask_ai=_AI(), token_limit=10)
    assert len(plan.chunks) == 1
