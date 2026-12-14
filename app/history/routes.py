from fastapi import APIRouter, Depends, HTTPException
from app.shared.security import get_current_user
from app.history.models import DocNoteIn, DocNoteOut
from app.history import doc_note

doc_router = APIRouter()    # /documents/{docId}/note (รอบ ฉ · ทางเดิม /history และ /notes ลบแล้วรอบ 4ค)

# ---------------------------------------------------------------- โน้ตแบบใหม่ (รอบ ฉ)

def _http(e: doc_note.NoteError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


@doc_router.get("/{docId}/note", response_model=DocNoteOut)
def get_doc_note(docId: str, uid: str = Depends(get_current_user)):
    try:
        return doc_note.get_note(uid, docId)
    except doc_note.NoteError as e:
        raise _http(e)


@doc_router.put("/{docId}/note", response_model=DocNoteOut)
def put_doc_note(docId: str, body: DocNoteIn, uid: str = Depends(get_current_user)):
    try:
        return doc_note.save_note(uid, docId, body.content)
    except doc_note.NoteError as e:
        raise _http(e)
