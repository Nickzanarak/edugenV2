from fastapi import APIRouter
from app.shared.config import settings

router = APIRouter()

@router.get("/health")
def health():
    return {"ok": True, "version": settings.VERSION}
