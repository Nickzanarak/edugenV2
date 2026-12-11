from fastapi import APIRouter, Body, Depends, HTTPException
from typing import List, Optional
from app.shared.security import get_current_user
from app.bank.models import (QuestionIn, QuestionOut, QuizCreateIn, QuizOut,
                             BankSetOut, BankSetListOut, BankQuestionOut, BankSetQuestionsOut)
from app.bank.bank_service import BankService
from app.bank import sets_service as sets

router = APIRouter()        # ทางเดิม /bank/questions /bank/quizzes (ไม่แตะ)
sets_router = APIRouter()   # คลังแบบใหม่ /bank/sets (รอบ ฉ)

@router.get("/questions", response_model=List[QuestionOut])
def bank_list_questions(uid: str = Depends(get_current_user)):
    return BankService.list_questions(uid)

@router.post("/questions", response_model=QuestionOut)
def bank_create_question(body: QuestionIn, uid: str = Depends(get_current_user)):
    return BankService.create_question(uid, body)

@router.patch("/questions/{qid}", response_model=QuestionOut)
def bank_update_question(qid: int, body: QuestionIn, uid: str = Depends(get_current_user)):
    return BankService.update_question(uid, qid, body)

@router.get("/quizzes", response_model=List[QuizOut])
def bank_list_quizzes(uid: str = Depends(get_current_user)):
    return BankService.list_quizzes(uid)

@router.post("/quizzes", response_model=QuizOut)
def bank_create_quiz(body: QuizCreateIn, uid: str = Depends(get_current_user)):
    return BankService.create_quiz(uid, body)

@router.patch("/quizzes/{quiz_id}", response_model=QuizOut)
def bank_update_quiz(quiz_id: int, body: QuizCreateIn, uid: str = Depends(get_current_user)):
    return BankService.update_quiz(uid, quiz_id, body)

@router.post("/quizzes/{quiz_id}/questions", response_model=QuestionOut)
def bank_add_question_to_set(quiz_id: int, body: QuestionIn, uid: str = Depends(get_current_user)):
    return BankService.add_question_to_set(uid, quiz_id, body)

@router.delete("/quizzes/{quiz_id}")
def bank_delete_quiz(quiz_id: int, uid: str = Depends(get_current_user)):
    return BankService.delete_quiz(uid, quiz_id)


# ---------------------------------------------------------------- คลังแบบใหม่ (รอบ ฉ · 02 B1–B5)
# error ตอบ {"detail": {"code", "message"}} หน้าเว็บแปลง code เป็นข้อความไทยเอง

def _http(e: sets.BankError) -> HTTPException:
    return HTTPException(e.status, {"code": e.code, "message": e.message})


def _call(fn, *args):
    try:
        return fn(*args)
    except sets.BankError as e:
        raise _http(e)


def _title(body) -> object:
    if body is not None and not isinstance(body, dict):
        raise _http(sets.BankError("bad_request", "ต้องส่ง JSON object", 400))
    return (body or {}).get("title")


@sets_router.get("/sets", response_model=BankSetListOut)
def list_sets(docId: Optional[str] = None, qid: Optional[str] = None,
              uid: str = Depends(get_current_user)):
    """?docId=&qid= (ไม่บังคับ) = แต่ละชุดบอก hasQuestion ว่ามีข้อนี้จากข้อสอบนี้แล้วไหม"""
    return _call(sets.list_sets, uid, docId, qid)


@sets_router.post("/sets", response_model=BankSetOut)
def create_set(body=Body(None, examples=[{"title": "ทบทวนสุขศึกษา ม.2"}]),
               uid: str = Depends(get_current_user)):
    return _call(sets.create_set, uid, _title(body))


@sets_router.patch("/sets/{setId}", response_model=BankSetOut)
def rename_set(setId: str, body=Body(..., examples=[{"title": "ชื่อใหม่"}]),
               uid: str = Depends(get_current_user)):
    return _call(sets.rename_set, uid, setId, _title(body))


@sets_router.delete("/sets/{setId}")
def delete_set(setId: str, uid: str = Depends(get_current_user)):
    return _call(sets.delete_set, uid, setId)


@sets_router.get("/sets/{setId}/questions", response_model=BankSetQuestionsOut)
def list_set_questions(setId: str, uid: str = Depends(get_current_user)):
    return _call(sets.list_questions, uid, setId)


@sets_router.post("/sets/{setId}/questions", response_model=BankQuestionOut)
def add_set_question(setId: str, body=Body(..., examples=[
        {"docId": "Xk3…", "qid": "a1b2c3d4e5"},
        {"type": "mcq", "question": "ข้อใดเป็นแหล่งโปรตีน", "choices": ["ไข่", "ข้าว"],
         "answer": "ก", "explain": ""}]),
        uid: str = Depends(get_current_user)):
    """เก็บจากผลสอบ {docId, qid} หรือเพิ่มเอง {type, question, choices, answer, explain} · ซ้ำ = 409 duplicate"""
    return _call(sets.add_question, uid, setId, body)


@sets_router.patch("/sets/{setId}/questions/{qId}", response_model=BankQuestionOut)
def update_set_question(setId: str, qId: str, body=Body(...), uid: str = Depends(get_current_user)):
    return _call(sets.update_question, uid, setId, qId, body)


@sets_router.delete("/sets/{setId}/questions/{qId}")
def delete_set_question(setId: str, qId: str, uid: str = Depends(get_current_user)):
    return _call(sets.delete_question, uid, setId, qId)
