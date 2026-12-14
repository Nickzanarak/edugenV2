"""ออกข้อสอบโหมดปกติ (ถามจากเนื้อหา) — ตัวประกอบ prompt + ตัวตรวจข้อที่ AI ส่งมา

_gen_mcq_once / _gen_tf_once คือตัวประกอบ prompt โหมดปกติ ผู้เรียกคือ app/quiz/generator.py
(ส่ง whole / spread / create มาเพิ่ม) · applied.py ยืม _has_banned_choice
ข้อความ prompt แช่แข็ง: tools/check_prompt.py เทียบทุกตัวอักษร (6/6)

รอบ 4ค ลบทางเดิม /quiz/topics /quiz/mcq /quiz/tf พร้อมตัวกระจายงานเดิม
(extract_topics, generate_mcq/tf, _generate_batch, _generate_from_text) · ดูของเดิมได้ที่ tag v0.4.0
"""
from typing import Any, Dict, List, Optional

from app.shared.config import settings
from app.shared.ai_service import client
from app.quiz.nlp import filter_near_dups
from app.chunking.chunking import sample_across_document
from app.shared.text import safe_json_loads
from app.quiz import prompts as P
from app.quiz.prompts import source as S


class QuizService:
    CHOICE_LETTERS = ["ก", "ข", "ค", "ง", "จ", "ฉ"]

    @staticmethod
    def _log_fail(step: str, e: Exception) -> None:
        """บอกใน log ว่าขั้นไหนถาม AI ไม่สำเร็จ และเพราะอะไร (บรรทัดเดียว)"""
        reason = str(e).replace("\n", " ").strip()
        print(f"[TIME] quiz: {step} ล้มเหลว ({type(e).__name__}: {reason[:160]})")

    BANNED_PATTERNS = [
        "ทั้งหมดที่กล่าวมา", "ทุกข้อข้างต้น", "ถูกทุกข้อ", "ผิดทุกข้อ",
        "ทั้งหมดข้างต้น", "ไม่มีข้อใดถูก", "ไม่มีข้อถูก", "ไม่ถูกสักข้อ",
        "all of the above", "none of the above",
    ]

    @staticmethod
    def _normalize_exclude(exclude) -> List[Dict[str, str]]:
        """ทำรายการข้อที่มีอยู่แล้วให้เป็นรูปเดียวกัน {question, answer}

        รับได้ทั้งข้อความล้วน (แบบเดิม) และ dict ที่มีเฉลยมาด้วย (แบบใหม่)
        เฉลยช่วยให้ AI ตัดสินได้ว่าข้อใหม่ซ้ำของเดิมจริงไหม
        """
        out: List[Dict[str, str]] = []
        for x in (exclude or []):
            if isinstance(x, dict):
                q = str(x.get("question") or "").strip()
                a = str(x.get("answer") or x.get("answer_text") or "").strip()
            elif hasattr(x, "question"):
                # Pydantic แปลง JSON เป็นอ็อบเจ็กต์ ไม่ใช่ dict จึงต้องรับกรณีนี้ด้วย
                q = str(getattr(x, "question", "") or "").strip()
                a = str(getattr(x, "answer", "") or "").strip()
            else:
                q, a = str(x).strip(), ""
            if q:
                out.append({"question": q, "answer": a})
        return out

    @staticmethod
    def _is_valid_tf(q: Dict[str, Any]) -> bool:
        """ตาข่ายกันพลาด: ตรวจแค่รูปแบบว่าข้อสอบถูก/ผิดใช้งานได้ (มีคำถาม, answer ตีความได้)"""
        if not str(q.get("question") or "").strip():
            return False
        ans = str(q.get("answer") or "").strip().lower()
        return ans in ("true", "จริง", "ถูก", "t", "1", "false", "เท็จ", "ผิด", "f", "0")

    @staticmethod
    def _clamp_choices(choices_count: Optional[int]) -> int:
        try:
            c = int(choices_count or 4)
        except (TypeError, ValueError):
            c = 4
        return max(4, min(6, c))

    @staticmethod
    def _is_valid_mcq(q: Dict[str, Any], cc: int) -> bool:
        """ตาข่ายกันพลาด: ตรวจว่าข้อสอบที่ AI ส่งมาใช้งานได้จริง
        (prompt สั่งไปแล้วแต่ AI ไม่ทำตามได้เสมอ จึงต้องเช็คซ้ำที่โค้ด)
        """
        choices = q.get("choices") or []
        if not isinstance(choices, list) or len(choices) != cc:
            return False

        # ตัวเลือกต้องไม่ว่างและไม่ซ้ำกันเอง
        texts = []
        for c in choices:
            t = QuizService._strip_choice_prefix(str(c)).strip().lower()
            if not t:
                return False
            texts.append(t)
        if len(set(texts)) != len(texts):
            return False

        # answer ต้องเป็นตัวอักษรที่อยู่ในช่วงตัวเลือกจริง
        ans = str(q.get("answer", "")).strip()
        return ans in QuizService.CHOICE_LETTERS[:cc]

    @staticmethod
    def _strip_choice_prefix(text: str) -> str:
        """ตัดหัวข้อแบบ 'ก) ' หรือ 'ก. ' ออก เพื่อเทียบเนื้อความจริง"""
        t = text.strip()
        for letter in QuizService.CHOICE_LETTERS:
            for sep in (") ", ". ", ")", "."):
                pre = letter + sep
                if t.startswith(pre):
                    return t[len(pre):]
        return t

    @staticmethod
    def _has_banned_choice(q: Dict[str, Any]) -> bool:
        for c in q.get("choices") or []:
            text = str(c).lower()
            if any(p in text for p in QuizService.BANNED_PATTERNS):
                return True
        return False

    @staticmethod
    def topics_prompt(content: str) -> str:
        """คำสั่งดึงหัวข้อ (ใช้ร่วมกับข้อสอบแบบใหม่ ซึ่งส่งทั้งก้อน · รอบ ง)"""
        return f"""
สกัดหัวข้อ/แนวคิดสำคัญจากเนื้อหาด้านล่าง (ไม่เกิน 30 หัวข้อ)
ตอบ JSON: {{"topics":["หัวข้อ1","หัวข้อ2"]}}
เนื้อหา:
{content}
"""

    # ------------------------------------------------------------------ ตัวประกอบ prompt (แช่แข็ง)

    @staticmethod
    def _gen_mcq_once(
        ctx: str,
        n: int,
        exclude_list: List[str],
        topic_hints: Optional[List[str]] = None,
        difficulty: Optional[str] = "medium",
        choices_count: Optional[int] = 4,
        mode: Optional[str] = P.MODE_SOURCE,
        *,
        whole: bool = False,
        spread: str = "",
        create=None,
    ) -> List[Dict[str, Any]]:
        """whole / spread / create ใช้กับข้อสอบแบบใหม่ (รอบ ง) ค่าเริ่มต้น = ของเดิมทุกตัวอักษร
        whole  = ส่งทั้งก้อน ไม่ตัดเหลือ 30,000 ตัวอักษร
        spread = บรรทัดสั่งให้กระจาย (ก้อนจากทางสำรอง) · "" = ไม่เติม
        create = ตัวเรียก AI (งานเบื้องหลังตั้งเวลารอเอง) · None = ตัวเดิม
        mode   = รับไว้ให้ผู้เรียกเดิม มีแต่โหมดปกติแล้ว
        """
        exclude_block = S.exclude_block(exclude_list, settings.EXCLUDE_LIST_LIMIT)
        topic_block = S.topic_block(topic_hints, n)
        content = ctx.strip() if whole else sample_across_document(ctx, settings.CTX_CHAR_LIMIT)
        spread_block = f"- {spread}\n" if spread else ""

        difficulty_block = P.difficulty_block(difficulty)
        answer_rules = S.ANSWER_RULES_MCQ
        shuffle_line = S.SHUFFLE_ANSWER_LINE

        cc = QuizService._clamp_choices(choices_count)
        letters = QuizService.CHOICE_LETTERS[:cc]
        letters_text = " ".join(letters)
        choices_example = ", ".join(f'"{l}) ..."' for l in letters)
        answer_options = "|".join(letters)
        mcq_json = S.mcq_json(choices_example, answer_options)

        prompt = f"""
สร้างข้อสอบปรนัย {n} ข้อ จากเนื้อหาด้านล่าง
- แต่ละข้อต้องมีตัวเลือก {cc} ตัวเลือกพอดี คือ {letters_text} เท่านั้น ห้ามมากหรือน้อยกว่านี้
- คำตอบถูกมีเพียงข้อเดียว
{spread_block}
*** ข้อห้ามเด็ดขาด (สำคัญที่สุด) ***
ห้ามสร้างตัวเลือกที่รวมตัวเลือกอื่น เช่น "ทั้งหมดที่กล่าวมา", "ถูกทุกข้อ", "ข้อ ก และ ข", "ไม่มีข้อใดถูก", "ทุกข้อข้างต้น" หรือข้อความใด ๆ ที่มีความหมายทำนองนี้ — เด็ดขาด ทุกกรณี
ตัวเลือกทุกตัวต้องเป็นคำตอบที่เป็นอิสระต่อกัน และมีเพียงตัวเดียวที่ถูก

{answer_rules}

*** คุณภาพของตัวเลือก ***
- ตัวเลือกลวงทุกตัวต้องเกี่ยวข้องกับเนื้อหา ห้ามใส่ตัวเลือกที่ไม่มีความหมายเพื่อให้ครบจำนวน
- ความยาวของทุกตัวเลือกต้องใกล้เคียงกัน ห้ามให้ข้อที่ถูกยาวกว่าข้ออื่นอย่างชัดเจน
  (ไม่งั้นผู้สอบเดาได้จากความยาวโดยไม่ต้องอ่านเนื้อหา)
- ตัวเลือกห้ามซ้ำกันเอง และห้ามมีสองตัวเลือกที่ความหมายเหมือนกัน
{shuffle_line}- คำถามต้องอ่านเข้าใจได้ด้วยตัวเอง ห้ามอ้างถึงสิ่งที่ผู้สอบมองไม่เห็น เช่น "จากภาพด้านบน", "ตามตารางนี้"
- ถ้าเนื้อหาไม่พอจะสร้างตัวเลือกลวงที่ดีครบ {cc} ตัว ให้เปลี่ยนไปตั้งคำถามจากแง่มุมอื่นของเนื้อหาแทน
- ตอบ JSON: {mcq_json}

{difficulty_block}
{topic_block}{exclude_block}
เนื้อหา:
{content}
"""
        r = (create or client.chat.completions.create)(
            model=settings.AI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        data = safe_json_loads(r.choices[0].message.content, {"questions": []})
        questions = [
            q for q in data.get("questions", [])
            if not QuizService._has_banned_choice(q) and QuizService._is_valid_mcq(q, cc)
        ]
        return filter_near_dups(
            questions,
            [x["question"] for x in QuizService._normalize_exclude(exclude_list)],
            threshold=settings.NEAR_DUP_THRESHOLD,
        )

    @staticmethod
    def _gen_tf_once(
        ctx: str,
        n: int,
        exclude_list: List[str],
        topic_hints: Optional[List[str]] = None,
        difficulty: Optional[str] = "medium",
        mode: Optional[str] = P.MODE_SOURCE,
        *,
        whole: bool = False,
        spread: str = "",
        create=None,
    ) -> List[Dict[str, Any]]:
        """whole / spread / create ใช้กับข้อสอบแบบใหม่ (รอบ ง) ความหมายเดียวกับ _gen_mcq_once"""
        exclude_block = S.exclude_block(exclude_list, settings.EXCLUDE_LIST_LIMIT)
        topic_block = S.topic_block(topic_hints, n)
        spread_block = f"- {spread}\n" if spread else ""

        difficulty_block = P.difficulty_block(difficulty)
        answer_rules = S.ANSWER_RULES_TF
        rules_block = (answer_rules + "\n\n") if answer_rules else ""
        tf_json = S.TF_JSON
        content = ctx.strip() if whole else sample_across_document(ctx, settings.CTX_CHAR_LIMIT)

        prompt = f"""
สร้างข้อสอบ ถูก/ผิด จำนวน {n} ข้อ จากเนื้อหาด้านล่าง
- ให้เหตุผลสั้น ๆ ทุกข้อ
{spread_block}- ตอบ JSON: {tf_json}

{rules_block}{difficulty_block}
{topic_block}{exclude_block}
เนื้อหา:
{content}
"""
        r = (create or client.chat.completions.create)(
            model=settings.AI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.25,
            response_format={"type": "json_object"},
        )
        data = safe_json_loads(r.choices[0].message.content, {"questions": []})
        questions = [q for q in data.get("questions", []) if QuizService._is_valid_tf(q)]
        return filter_near_dups(
            questions,
            [x["question"] for x in QuizService._normalize_exclude(exclude_list)],
            threshold=settings.NEAR_DUP_THRESHOLD,
        )
