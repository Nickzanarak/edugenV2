from types import SimpleNamespace

from openai import OpenAI

from app.shared.config import settings

# timeout = กันคำขอค้างนาน (ค่าเริ่มต้นของ OpenAI คือ 600 วินาที ซึ่งนานเกินไปสำหรับเว็บ)
# max_retries = 1 เพื่อไม่ให้พลาดแล้วรอซ้ำหลายรอบจนผู้ใช้รอไม่ไหว
_raw_client = OpenAI(
    api_key=settings.OPENAI_API_KEY,
    timeout=settings.AI_TIMEOUT,
    max_retries=1,
)


def accepts_temperature(model: str) -> bool:
    """รุ่นนี้รับค่า temperature ที่เราตั้งเองไหม

    ตระกูล Luna (เช่น gpt-6-luna) รับได้แค่ค่าเริ่มต้น 1
    ส่งค่าอื่นไปจะโดนปฏิเสธ: "Only the default (1) value is supported" (error 400)
    """
    return "luna" not in (model or "").lower()


def _create(**kwargs):
    """ด่านเดียวที่ทุกการเรียก AI ในแอปต้องผ่าน

    ทุกจุดในแอปตั้ง temperature 0–0.3 ไว้ (ให้ตอบนิ่ง ๆ)
    ถ้ารุ่นที่ใช้ไม่รับ ตัด temperature ทิ้งก่อนส่ง แล้วรุ่นนั้นจะใช้ค่าเริ่มต้นของมันเอง
    ค่าอื่น (model, messages, response_format) ส่งต่อครบเหมือนเดิม
    """
    return _raw_client.chat.completions.create(**_fit_model(kwargs))


def _fit_model(kwargs):
    """ตัด temperature ทิ้งถ้ารุ่นนี้ไม่รับ ค่าอื่นส่งต่อครบ"""
    if "temperature" in kwargs and not accepts_temperature(kwargs.get("model", "")):
        return {k: v for k, v in kwargs.items() if k != "temperature"}
    return kwargs


def create_once(*, timeout: float, **kwargs):
    """เรียก AI 1 ครั้ง ตั้งเวลารอเอง และไม่ให้ไลบรารีลองซ้ำเอง (ผู้เรียกลองใหม่เอง)

    ใช้กับงานเบื้องหลัง (สรุปแบบใหม่ รอบ ค): งานไม่โดน Azure ตัดที่ 230 วิ จึงรอได้นานกว่า 90 วิ
    แต่ต้องคุมจำนวนครั้งที่ลอง ไม่งั้นงานยาวเกิน 10 นาทีแล้วถูกนับว่าพัง
    """
    return _raw_client.with_options(timeout=timeout, max_retries=0).chat.completions.create(
        **_fit_model(kwargs))


# ทุกไฟล์เรียกแบบเดิม: client.chat.completions.create(...) แต่จะวิ่งผ่าน _create ก่อนเสมอ
client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=_create)))
