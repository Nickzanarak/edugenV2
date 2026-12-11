from fastapi import APIRouter, Depends, HTTPException
from app.shared.security import get_current_user
from app.history.models import QuizHistoryIn, RenameHistoryIn, DocNoteIn, DocNoteOut
from app.history.history_service import HistoryService
from app.history import doc_note

router = APIRouter()        # ทางเดิม /history (ไม่แตะ)
doc_router = APIRouter()    # ทางใหม่ /documents/{docId}/note (รอบ ฉ)

@router.post("/save")
def save_history_item(body: QuizHistoryIn, uid: str = Depends(get_current_user)):
    return HistoryService.save_history_item(uid, body)

@router.get("/list")
def get_history_list(uid: str = Depends(get_current_user)):
    return HistoryService.get_history_list(uid)

@router.delete("/{item_id}")
def delete_history_item(item_id: str, uid: str = Depends(get_current_user)):
    return HistoryService.delete_history_item(uid, item_id)

@router.patch("/{item_id}")
def rename_history_item(item_id: str, body: RenameHistoryIn, uid: str = Depends(get_current_user)):
    return HistoryService.rename_history_item(uid, item_id, body)

@router.patch("/update/{item_id}")
def update_history_item(item_id: str, body: QuizHistoryIn, uid: str = Depends(get_current_user)):
    return HistoryService.update_history_item(uid, item_id, body)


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
