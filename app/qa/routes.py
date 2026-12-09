from fastapi import APIRouter, Depends

from app.shared.security import get_current_user
from app.qa.models import QAIn
from app.qa.qa_service import QAService

router = APIRouter()


@router.post("")
def qa(body: QAIn, uid: str = Depends(get_current_user)):
    return QAService.answer(body.context or "", body.question or "")