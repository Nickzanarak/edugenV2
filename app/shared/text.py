import re
import json
from typing import Union

def clean_text(text: str) -> str:
    text = re.sub(r"\n{2,}", "\n\n", text or "")
    text = re.sub(r"[ ]{2,}", " ", text)
    return text.strip()

def strip_json_fence(s: str) -> str:
    s = (s or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?", "", s).strip()
        s = re.sub(r"```$", "", s).strip()
    return s

def safe_json_loads(s: str, fallback: Union[dict, list, None] = None):
    try:
        return json.loads(strip_json_fence(s))
    except Exception:
        return fallback if fallback is not None else {}