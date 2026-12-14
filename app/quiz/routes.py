from fastapi import APIRouter, BackgroundTasks, Body, Depends, HTTPException

from app.shared.security import get_current_user
from app.quiz import doc_quiz
from app.quiz.models import DocQuizOut, SubmitResultOut

# ---------- ข้อสอบ (รอบ ง) · main.py ต่อด้วย prefix "/documents" · ทางเดิม /quiz ลบแล้วรอบ 4ค ----------
# GET   /documents/{docId}/quiz          ข้อสอบ + คำตอบ + ผลส่งทุกครั้ง + สถานะงาน (หน้าเว็บถามซ้ำระหว่างออกข้อ)
# POST  /documents/{docId}/quiz/jobs     กดสร้าง {type, mode, difficulty, choices, count} ตอบทันที ทำต่อเบื้องหลัง
# PATCH /documents/{docId}/quiz/answers  บันทึกคำตอบที่เลือก {qid: คำตอบ} · ข้อที่ส่งแล้วแก้ไม่ได้
# POST  /documents/{docId}/quiz/submit   กดส่ง → {no, score, total}
# POST  /documents/{docId}/quiz/retake   ทำใหม่: ล้างคำตอบและการล็อก (ผลส่งเดิมเก็บไว้)
# error ตอบ {"detail": {"code": "...", "message": "..."}}
doc_router = APIRouter()


def _http(e: doc_quiz.QuizError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


@doc_router.get("/{docId}/quiz", response_model=DocQuizOut)
def get_document_quiz(docId: str, uid: str = Depends(get_current_user)):
    try:
        return doc_quiz.get(uid, docId)
    except doc_quiz.QuizError as e:
        raise _http(e)


@doc_router.post("/{docId}/quiz/jobs", response_model=DocQuizOut)
def start_document_quiz(docId: str, background_tasks: BackgroundTasks, body: dict = Body(...),
                        uid: str = Depends(get_current_user)):
    try:
        view, job_id, req = doc_quiz.start(uid, docId, body)
    except doc_quiz.QuizError as e:
        raise _http(e)
    if job_id:
        background_tasks.add_task(doc_quiz.run, uid, docId, job_id, req)
    return view


@doc_router.patch("/{docId}/quiz/answers")
def save_document_quiz_answers(docId: str, body: dict = Body(...), uid: str = Depends(get_current_user)):
    try:
        doc_quiz.save_answers(uid, docId, body)
    except doc_quiz.QuizError as e:
        raise _http(e)
    return {"ok": True}


@doc_router.post("/{docId}/quiz/submit", response_model=SubmitResultOut)
def submit_document_quiz(docId: str, uid: str = Depends(get_current_user)):
    try:
        return doc_quiz.submit(uid, docId)
    except doc_quiz.QuizError as e:
        raise _http(e)


@doc_router.post("/{docId}/quiz/retake", response_model=DocQuizOut)
def retake_document_quiz(docId: str, uid: str = Depends(get_current_user)):
    try:
        return doc_quiz.retake(uid, docId)
    except doc_quiz.QuizError as e:
        raise _http(e)
