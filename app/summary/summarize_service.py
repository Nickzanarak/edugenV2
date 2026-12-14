"""ตัวกรอง "ตัวเลขสำคัญ" ของผลสรุป — app/summary/doc_summary.py ยืมใช้

รอบ 4ค ลบทางเดิม /summarize พร้อม Map-Reduce เดิม (_map_one_chunk, _reduce, _summarize_single, summarize)
เหลือแค่ตัวช่วยที่สรุปแบบใหม่ใช้ · ดูของเดิมได้ที่ tag v0.4.0
"""
from typing import Dict, List


class SummarizeService:
    # ---------------- helper ----------------
    @staticmethod
    def _norm_list(x):
        return x if isinstance(x, list) else []

    @staticmethod
    def _norm_str(x):
        return (x or "").strip()

    # ---- เกณฑ์กรอง data_points (ส่วน "ตัวเลขสำคัญ") ----
    MAX_DP_VALUE_LEN = 24     # ค่ายาวกว่านี้ = ประโยค ไม่ใช่ตัวเลข
    MAX_DP_LABEL_LEN = 40     # label ยาวกว่านี้ตัดแล้วใส่ …
    MAX_DP_UNIT_LEN = 15      # หน่วยจริงสั้นเสมอ (%, °C, องศาเซลเซียส, เมตรต่อวินาที)


    #AI ชอบส่งของที่ไม่ใช่ตัวเลขมา การ์ดเลยดูพังหรือไม่มีประโยชน์ จึงต้องมีด่านกรองก่อนแสดง
    @staticmethod
    def _clean_data_points(dps) -> List[Dict[str, str]]:
        """กรองให้เหลือเฉพาะ 'ตัวเลข' ที่แสดงในการ์ดได้สวย
        กฎทั้งหมดเป็นกฎทั่วไป ใช้ได้กับเอกสารทุกสาขาวิชา ไม่ผูกกับเรื่องใดเรื่องหนึ่ง
        """
        out: List[Dict[str, str]] = [] # ตะกร้าเก็บตัวที่ผ่านการตรวจ
        seen_labels = set()            # สมุดจดชื่อ (label) ที่เก็บไปแล้ว ไว้เช็กชื่อซ้ำ

        
        for d in SummarizeService._norm_list(dps):  # ไล่ทีละตัว (ถ้าที่ส่งมาไม่ใช่รายการ ใช้รายการว่างแทน)

            if not isinstance(d, dict):             # ไม่ใช่กล่องข้อมูลแบบ {...} (เช่น AI ส่งมาเป็นข้อความเปล่าๆ) → ข้ามตัวนี้
                continue

            label = SummarizeService._norm_str(d.get("label", "")) # หยิบชื่อ (ถ้าไม่มีใช้ "") แล้วตัดช่องว่างหัวท้าย
            value = SummarizeService._norm_str(d.get("value", "")) # หยิบค่า
            unit = SummarizeService._norm_str(d.get("unit", ""))   # หยิบหน่วย

            if not label or not value: # ไม่มีชื่อ หรือไม่มีค่า จะข้ามตัวนี้ (การ์ดต้องมีทั้งชื่อและตัวเลข)
                continue

            # กฎ 1: ต้องขึ้นต้นด้วยตัวเลข — ส่วนนี้คือ "ตัวเลขสำคัญ"
            # ตัดพวกชื่อรุ่น/ชื่อสถานที่/ชื่อเครื่อง เช่น Standard_B1ls, East Asia, my-web
            if not value[0].isdigit():
                continue

            # กฎ 2: ตัวเลขจริงมีจุดทศนิยมได้ไม่เกิน 1 จุด
            # ตัดรหัสอ้างอิงที่หน้าตาเหมือนตัวเลข เช่น IP address, เลขเวอร์ชัน, เลขมาตรา
            if value.count(".") > 1:
                continue

            # กฎ 3: ยาวไม่เกิน 24 ตัวอักษร และห้ามมีจุลภาค กันประโยคและรายการ
            if len(value) > SummarizeService.MAX_DP_VALUE_LEN:
                continue
            if "," in value or ";" in value:
                continue

            # กฎ 4: ชื่อ ซ้ำ เก็บอันแรกพอ (กันรายการซ้ำซากประเภทเดียวกัน)
            key = " ".join(label.split()).lower() # ทำชื่อให้เป็นแบบเดียวกันไว้ใช้เทียบ: เว้นวรรคซ้อนเหลือช่องเดียว + อังกฤษเป็นตัวพิมพ์เล็ก

            if key in seen_labels: # ถ้าชื่อนี้อยู่ในสมุดแล้ว = ซ้ำ
                continue           # ข้ามตัวนี้
            seen_labels.add(key)   # ชื่อใหม่ จะจดลงสมุด

            if len(label) > SummarizeService.MAX_DP_LABEL_LEN:  # ชื่อยาวเกิน 40 ตัวอักษร จะ ตัดให้สั้น แล้วต่อ "…" กันมันจะล้นกล่องหน้าเว็บ
                label = label[: SummarizeService.MAX_DP_LABEL_LEN].rstrip() + "…"

            # กฎ 5: ถ้า value มีตัวอักษรอยู่แล้ว (เช่น "0.5 GiB") แปลว่ามีหน่วยในตัว
            # ไม่ต้องต่อ unit เข้าไปอีก ไม่งั้นได้ "0.5 GiBmemory"
            has_letters = any(c.isalpha() for c in value) # ไล่ดูทุกตัวอักษรในค่า มีตัวหนังสือปนอยู่ไหม (ไทยหรืออังกฤษก็ได้)

            if has_letters or len(unit) > SummarizeService.MAX_DP_UNIT_LEN: # มีหน่วยในค่าแล้ว หรือหน่วยยาวเกิน 15 ตัว จะ ไม่ใช้หน่วยแยก
                unit = ""

            # แพ็กใส่ตะกร้า
            item: Dict[str, str] = {"label": label, "value": value} # ชื่อ กับ ค่า

            if unit:                    #ถ้ามีหน่วย
                item["unit"] = unit     #เขียนเพิ่มลงไปในตะกร้า

            out.append(item)  #เอา item (ตัวเลข) ไปใส่ต่อท้ายได้ อันนี้คือผ่านทุกด่านแล้ว      

        return out
