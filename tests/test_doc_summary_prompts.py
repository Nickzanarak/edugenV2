"""เทสต์ตัวสร้าง prompt สรุปแบบใหม่ (app/summary/doc_prompts.py) · ไม่เรียก AI

ตามไฟล์ไอเดีย 02: งบ = 1/4 ของเอกสาร (300–5,000) · แบ่งงบตามขนาดเรื่อง · ทุกหัวข้อมีช่วงหน้า
และคำตอบเจ้าของรอบ ค: ตัวเลขสำคัญเป็นตัวเลขเท่านั้น · ก้อนเดียวส่งเนื้อหาตรง ๆ (ไม่หั่นประโยค)
"""
import pytest

import app.summary.doc_prompts as dp


# ---------- งบความยาว ----------

@pytest.mark.parametrize("chars, want", [
    (0, 300), (750, 300), (1200, 300), (3000, 750), (12000, 3000),
    (20000, 5000), (183101, 5000),
])
def test_budget_is_quarter_of_document_between_300_and_5000(chars, want):
    assert dp.budget_for(chars) == want


def test_targets_full_budget_match_idea_file():
    t = dp.targets(5000)
    assert (t.ov_min, t.ov_max) == (3, 6)          # ภาพรวม 3–6 ประโยค (ไม่เปลี่ยน)
    assert (t.kp_min, t.kp_max) == (6, 8)          # ประเด็นสำคัญ 6–8
    assert t.dp_max == 10                          # ตัวเลขเด่น 8–10
    assert t.sections_budget == 3500


def test_targets_shrink_for_short_documents():
    t = dp.targets(530)
    assert t.ov_max <= 2 and t.kp_max <= 3 and t.dp_max <= 3
    assert t.ov_min >= 1 and t.kp_min >= 2
    assert t.sections_budget == 371


def test_targets_never_go_backwards_as_budget_grows():
    prev = dp.targets(300)
    for b in range(300, 5001, 50):
        t = dp.targets(b)
        assert t.ov_max >= prev.ov_max and t.kp_max >= prev.kp_max and t.dp_max >= prev.dp_max
        assert t.ov_min <= t.ov_max and t.kp_min <= t.kp_max
        prev = t


# ---------- ขนาดเรื่อง ----------

def _pdf_box(no, pages, groups, chars_per_page=None):
    chars_per_page = chars_per_page or {}
    text = "\n\n".join(f"[หน้า {p}]\n" + "ก" * chars_per_page.get(p, 100) for p in pages)
    return {"no": no, "start": pages[0], "end": pages[-1], "chars": len(text),
            "groups": [{"start": s, "end": e} for s, e in groups], "text": text}


def test_topic_sizes_pdf_counts_characters_per_topic_from_page_labels():
    box = _pdf_box(1, [1, 2, 3, 4], [(1, 1), (2, 4)], {1: 50, 2: 300, 3: 300, 4: 300})
    sizes = dp.topic_sizes([box], "pdf")
    assert [(s.start, s.end) for s in sizes] == [(1, 1), (2, 4)]
    assert sizes[0].chars == 50 and sizes[1].chars == 900


def test_topic_sizes_typed_text_split_chunk_by_page_share():
    box = {"no": 1, "start": 1, "end": 4, "chars": 6000, "text": "x" * 6000,
           "groups": [{"start": 1, "end": 1}, {"start": 2, "end": 4}]}
    sizes = dp.topic_sizes([box], "text")
    assert [s.chars for s in sizes] == [1500, 4500]


def test_topic_lines_split_budget_by_size_with_floor():
    sizes = [dp.TopicSize(1, 6, 6000), dp.TopicSize(7, 50, 90000), dp.TopicSize(51, 52, 400)]
    lines = dp.topic_budget_lines(sizes, 3500)
    assert lines[0] == "- หน้า 1–6 → ราว 200 ตัวอักษร"
    assert lines[1] == "- หน้า 7–50 → ราว 3,250 ตัวอักษร"
    assert lines[2] == "- หน้า 51–52 → ราว 100 ตัวอักษร"   # เรื่องเล็กได้ขั้นต่ำ 100 (ยังต้อง 1–2 ประโยค)


def test_topic_line_single_page():
    assert dp.topic_budget_lines([dp.TopicSize(9, 9, 10)], 1000) == ["- หน้า 9 → ราว 1,000 ตัวอักษร"]


# ---------- prompt สรุปแต่ละก้อน (Map) ----------

def test_map_prompt_asks_page_range_per_section():
    p = dp.map_prompt("[หน้า 7]\nหัวใจมี 4 ห้อง")
    assert '"start"' in p and '"end"' in p and "[หน้า N]" in p
    assert p.rstrip().endswith("[หน้า 7]\nหัวใจมี 4 ห้อง")


def test_map_prompt_drops_name_example_but_keeps_old_rules():
    p = dp.map_prompt("x")
    assert "Kwak Noh-Jung" not in p and "CEO" not in p
    assert "ดึงได้ถึง 8 รายการต่อก้อน" in p
    assert "ห้ามย่อจนเหลือแต่ใจความกว้าง ๆ" in p



MAP_IMAGE_RULE = ("- ถ้ามีคำอธิบายรูปภาพ/แผนภาพที่มีเนื้อหาวิชา (แผนภาพ ตาราง กราฟ โค้ด) ให้ถือเป็นเนื้อหาปกติ "
                  "แต่ภาพตกแต่งที่ไม่มีเนื้อหาวิชา (เช่น ภาพเปิดบท ภาพปก) ไม่ต้องสรุป")
REDUCE_IMAGE_RULE = "- ตัดคำบรรยายภาพตกแต่งที่ไม่มีเนื้อหาวิชา และข้อมูลจัดพิมพ์ (ผู้ออกแบบปก ลิขสิทธิ์) ออก"


def test_map_prompt_skips_decorative_images():
    # ผลเทสต์ automata รอบ 1: สรุปภาพเปิดบท 6 หัวข้อ + ชื่อผู้แต่งบนปกที่ตัวอ่านภาพอ่านผิด (เจ้าของ OK แก้ 2026-12-10)
    p = dp.map_prompt("x")
    assert MAP_IMAGE_RULE in p
    assert "- ถ้ามีคำอธิบายรูปภาพ/แผนภาพ ให้ถือเป็นเนื้อหาปกติ" not in p


# ---------- prompt รวม (Reduce) ----------

def _reduce(**kw):
    args = dict(total_chunks=9, merged_input='{"sections": []}', dps_input="[]",
                t=dp.targets(5000), topic_lines=["- หน้า 1–6 → ราว 200 ตัวอักษร"])
    args.update(kw)
    return dp.reduce_prompt(**args)


def test_reduce_prompt_has_budget_and_topic_table():
    p = _reduce()
    assert "5,000" in p and "3,500" in p
    assert "- หน้า 1–6 → ราว 200 ตัวอักษร" in p
    assert "3–6 ประโยค" in p and "6–8 ข้อ" in p and "ไม่เกิน 10 รายการ" in p


def test_reduce_prompt_drops_make_it_long_rules():
    p = _reduce()
    assert "ไม่ใช่ย่อซ้ำ" not in p
    assert "3-6 ประโยค ไม่ใช่ประโยคเดียว" not in p
    assert "ต้องได้ 1-2 หัวข้อเท่านั้น" not in p


def test_reduce_prompt_cuts_decorative_images_and_print_info():
    p = _reduce()
    budget_part = p.split("*** วิธีย่อให้อยู่ในงบ ***", 1)[1].split("*** ห้ามมีเรื่องไหนหาย ***", 1)[0]
    assert REDUCE_IMAGE_RULE in budget_part


def test_reduce_prompt_keeps_page_ranges_and_inputs():
    p = _reduce(merged_input='{"sections": [{"title": "ก"}]}', dps_input='[{"label": "x"}]')
    assert '"start"' in p and "start ที่น้อยที่สุด" in p
    assert p.rstrip().endswith('ตัวเลขดิบให้เลือก:\n[{"label": "x"}]')
    assert '{"sections": [{"title": "ก"}]}' in p


# ---------- เอกสารก้อนเดียว ----------

def test_single_prompts_send_text_as_is_with_budget():
    t = dp.targets(750)
    p1 = dp.single_sections_prompt("[หน้า 1]\nดาวเคราะห์มี 8 ดวง", t)
    assert "[หน้า 1]\nดาวเคราะห์มี 8 ดวง" in p1
    assert "รายการประโยค" not in p1 and "5–9 หัวข้อ" not in p1
    assert f"{t.sections_budget:,}" in p1 and '"start"' in p1
    p2 = dp.single_overview_prompt("[หน้า 1]\nดาวเคราะห์มี 8 ดวง", [{"title": "ดาว", "summary": "s"}], t)
    assert "[หน้า 1]\nดาวเคราะห์มี 8 ดวง" in p2 and '"ดาว"' in p2
    assert f"{t.ov_min}–{t.ov_max} ประโยค" in p2 and f"{t.kp_min}–{t.kp_max} ข้อ" in p2


def test_single_overview_prompt_numbers_only_for_data_points():
    p = dp.single_overview_prompt("x", [], dp.targets(5000))
    assert "ชื่อเฉพาะที่สำคัญ" not in p
    assert "ให้ดึงข้อมูลสำคัญสั้นๆ มาใส่ใน value แทน" not in p
    assert "ขึ้นต้นด้วยตัวเลข" in p
