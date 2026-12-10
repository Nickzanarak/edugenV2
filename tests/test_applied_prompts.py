"""ล็อกข้อความ prompt โหมดประยุกต์แบบใหม่ (app/quiz/prompts/convert.py · รอบ ง3)

ลายนิ้วมือ md5 ข้างล่างคำนวณจากร่างที่เจ้าของลองกับ AI จริงแล้ว
(Desktop\\EduGen-exp-applied-tf\\prompts.py · CONVERT_MCQ / TF_FROM_MCQ · 4 ตัวเลือก)
เทสต์นี้พัง = ข้อความ prompt เปลี่ยน → ต้องให้เจ้าของดูข้อความจริงและ OK ก่อน (★) แล้วค่อยแก้ค่าที่นี่
"""
import hashlib

from app.quiz.prompts import convert as CP

ITEMS = ["[ข้อ 1]\nตัวอย่าง\n"]
DRAFT_MD5 = {
    "easy": "97e8481c60e3843dcdc180c1337646fe",
    "medium": "2df08cdbc5e28cee9c4d797c114bcee8",
    "hard": "cd311d7591dc67cd1b0a21709170ebcf",
}
DRAFT_TF_MD5 = "3e580313f1820e80e0b979ee3ad1d2b2"


def _md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def test_convert_prompt_is_owner_tested_draft_at_four_choices():
    for level, want in DRAFT_MD5.items():
        assert _md5(CP.convert_mcq_prompt(level, 4, ITEMS)) == want, level


def test_tf_prompt_is_owner_tested_draft():
    assert _md5(CP.tf_from_mcq_prompt(ITEMS)) == DRAFT_TF_MD5


def test_more_choices_change_only_count_and_json():
    four = CP.convert_mcq_prompt("medium", 4, ITEMS)
    six = CP.convert_mcq_prompt("medium", 6, ITEMS)
    assert six == (four.replace("มีตัวเลือก 4 ตัว", "มีตัวเลือก 6 ตัว")
                   .replace('"choices":["...","...","...","..."]', '"choices":["...","...","...","...","...","..."]')
                   .replace('"answer":"ก|ข|ค|ง"', '"answer":"ก|ข|ค|ง|จ|ฉ"'))


def test_item_blocks_same_shape_as_owner_test():
    q = {"question": "ถาม", "choices": ["หนึ่ง", "สอง", "สาม", "สี่"], "answer": "ข", "explain": "เพราะ"}
    assert CP.convert_item(1, q, "[หน้า 3]\nเนื้อหา") == (
        "[ข้อ 1]\nคำถามเดิม: ถาม\nตัวเลือกเดิม:\nก) หนึ่ง\nข) สอง\nค) สาม\nง) สี่\n"
        "เฉลยเดิม: ข\nคำอธิบายเดิม: เพราะ\nเนื้อหาอ้างอิง:\n[หน้า 3]\nเนื้อหา\n")
    assert CP.tf_item(2, q, False) == (
        "[ข้อ 2] (ใช้ตัวลวง)\nโจทย์: ถาม\nตัวเลือก:\nก) หนึ่ง\nข) สอง\nค) สาม\nง) สี่\nเฉลย: ข\n")
