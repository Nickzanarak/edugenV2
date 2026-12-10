"""prompt ข้อสอบ

source.py  = โหมดปกติ (ถามจากเนื้อหา) แช่แข็ง: tools/check_prompt.py เทียบทุกตัวอักษร (6/6)
convert.py = โหมดประยุกต์แบบใหม่: แปลงข้อปกติเป็นข้อประยุกต์ (รอบ ง3 · app/quiz/applied.py)

โหมดประยุกต์แบบเดิม (เล่ม applied_core / math / language / general) ลบแล้ว 2026-12-10 (รอบ ง4)
"""
from app.quiz.prompts import source as S

MODE_SOURCE = "source"
MODE_APPLIED = "applied"
VALID_MODES = (MODE_SOURCE, MODE_APPLIED)


def normalize_mode(mode) -> str:
    """กันค่าแปลกปลอม ถ้าไม่รู้จักให้ถอยกลับไปโหมดปกติเสมอ"""
    key = (mode or MODE_SOURCE).strip().lower()
    return key if key in VALID_MODES else MODE_SOURCE


def difficulty_block(difficulty) -> str:
    """บล็อกระดับความยากของโหมดปกติ ถ้าค่าไม่ถูกต้องให้ถอยไป medium เหมือนเดิม"""
    key = (difficulty or "medium").strip().lower()
    return S.DIFFICULTY.get(key, S.DIFFICULTY["medium"]) + "\n"
