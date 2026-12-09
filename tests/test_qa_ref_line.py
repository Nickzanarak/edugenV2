"""ตัวแยกบรรทัดหน้าอ้างอิงท้ายคำตอบถาม-ตอบ (QAService._split_ref_line)

ตัวอย่าง 【】 มาจากคำตอบจริงของ gpt-6-luna ในเทสต์ถาม-ตอบ (Desktop\\EduGen-exp-hardqa)
"""
import pytest

from app.qa.qa_service import QAService

split = QAService._split_ref_line


# ----- แบบเดิม [ ] ต้องได้ผลเหมือนเดิม -----

@pytest.mark.parametrize("raw,answer,pages", [
    ("หัวใจมี 4 ห้อง\n[หน้าอ้างอิง: 3]", "หัวใจมี 4 ห้อง", [3]),
    ("หัวใจมี 4 ห้อง\n[หน้าอ้างอิง: 3,1]", "หัวใจมี 4 ห้อง", [1, 3]),
    ("หัวใจมี 4 ห้อง\n[ หน้าอ้างอิง ： 2, 5 ]  ", "หัวใจมี 4 ห้อง", [2, 5]),
    ("หัวใจมี 4 ห้อง", "หัวใจมี 4 ห้อง", []),
    ("ไม่พบในเนื้อหาที่ให้มา", "ไม่พบในเนื้อหาที่ให้มา", []),
])
def test_square_brackets_unchanged(raw, answer, pages):
    assert split(raw) == (answer, pages)


# ----- วงเล็บ 【】 ของ Luna -----

def test_luna_brackets_glued_to_answer():
    # เคสจริง: เขียนติดท้ายประโยค ไม่ขึ้นบรรทัดใหม่
    assert split("เครื่องจะยอมรับสตริงนั้น【หน้าอ้างอิง: 33】") == ("เครื่องจะยอมรับสตริงนั้น", [33])


def test_luna_brackets_several_pages():
    assert split("มีอย่างน้อยหนึ่งสถานะ【หน้าอ้างอิง: 61,64】") == ("มีอย่างน้อยหนึ่งสถานะ", [61, 64])


def test_luna_brackets_on_own_line():
    assert split("คำตอบ\n【หน้าอ้างอิง: 7】") == ("คำตอบ", [7])


def test_mixed_brackets():
    assert split("คำตอบ\n[หน้าอ้างอิง: 7】") == ("คำตอบ", [7])


# ----- เศษ 】【。 ห้อยท้าย -----

def test_trailing_junk_without_page_line():
    # เคสจริง: ไม่มีบรรทัดหน้า มีแต่เศษห้อยท้าย
    assert split("ใช้ได้กับกรณีที่ซับซ้อนที่สุดโดยทั่วไป】【。") == ("ใช้ได้กับกรณีที่ซับซ้อนที่สุดโดยทั่วไป", [])


def test_trailing_junk_after_page_line():
    assert split("คำตอบ【หน้าอ้างอิง: 12】。") == ("คำตอบ", [12])


def test_junk_before_page_line():
    assert split("คำตอบ】【。\n[หน้าอ้างอิง: 5]") == ("คำตอบ", [5])
