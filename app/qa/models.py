from pydantic import BaseModel


class QAIn(BaseModel):
    context: str
    question: str
