from fastapi import APIRouter, Depends, HTTPException

from app.shared.security import get_current_user
from app.progress import progress_service
from app.progress.models import ProgressOut

# ---------- ความก้าวหน้า (05-plan07 ข้อ 6.2) · main.py ต่อด้วย prefix "/progress" ----------
# GET /progress   ตัวเลขรวม + เล่มที่ควรทบทวน + ทุกเล่มที่ทำข้อสอบแล้ว (อ่านแค่ปกแฟ้ม)
# ห้ามย้ายไปไว้ใต้ /documents เพราะจะชนกับ /documents/{docId}
# error ตอบ {"detail": {"code": "...", "message": "..."}}
router = APIRouter()


@router.get("", response_model=ProgressOut)
def get_progress(uid: str = Depends(get_current_user)):
    try:
        return progress_service.get_progress(uid)
    except progress_service.ProgressError as e:
        raise HTTPException(e.status, {"code": e.code, "message": e.message})
