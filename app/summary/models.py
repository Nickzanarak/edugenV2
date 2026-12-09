from pydantic import BaseModel
from typing import List, Dict


class SummarizeOut(BaseModel):
    overview: str                       # ภาพรวม = ข้อความ
    key_points: List[str]               # ประเด็นสำคัญ = รายการข้อความ
    sections: List[Dict[str, str]]      # หัวข้อย่อย = รายการกล่อง {title, summary}
    data_points: List[Dict[str, str]]   # ตัวเลขสำคัญ = รายการกล่อง {label, value, unit}
