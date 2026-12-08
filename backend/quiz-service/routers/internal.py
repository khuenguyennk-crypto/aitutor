from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from common import delete_attempts, delete_quiz
from db import get_db
from generator import run_generation
from models import Attempt, Quiz, QuizClass
from security import verify_internal_key

router = APIRouter(prefix="/internal", tags=["Nội bộ"], dependencies=[Depends(verify_internal_key)])


class PracticeIn(BaseModel):
    user_id: int
    course_id: int
    class_ids: list[int] = []
    scope: str
    num_questions: int = 10
    title: str = ""


@router.post("/quizzes/practice")
def practice(body: PracticeIn):
    scope = body.scope.strip() or "toàn bộ tài liệu"
    job = {
        "kind": "PRACTICE", "owner_id": body.user_id, "course_id": body.course_id,
        "source_class_ids": body.class_ids, "match": "any", "link_class_ids": [],
        "title": body.title.strip() or f"Ôn tập {scope}", "scope": scope,
        "num": max(5, min(20, body.num_questions)),
    }
    return StreamingResponse(run_generation(job), media_type="text/event-stream")


@router.delete("/quizzes", status_code=204)
def cleanup(
    course_id: int = Query(default=None),
    class_id: int = Query(default=None),
    user_id: int = Query(default=None),
    creator_id: int = Query(default=None),
    db: Session = Depends(get_db),
):
    if course_id is not None:
        for quiz in db.query(Quiz).filter_by(course_id=course_id).all():
            delete_quiz(db, quiz)
    if class_id is not None:
        attempt_ids = []
        for a in db.query(Attempt).filter_by(class_id=class_id).all():
            attempt_ids.append(a.attempt_id)
        delete_attempts(db, attempt_ids)
        quiz_ids = []
        for r in db.query(QuizClass).filter_by(class_id=class_id).all():
            quiz_ids.append(r.quiz_id)
        db.query(QuizClass).filter_by(class_id=class_id).delete()
        db.flush()
        for quiz_id in quiz_ids:
            quiz = db.get(Quiz, quiz_id)
            if quiz is None or db.query(QuizClass).filter_by(quiz_id=quiz_id).count() > 0:
                continue
            quiz.is_public = False
            if quiz.created_by_id is None:
                delete_quiz(db, quiz)
    if user_id is not None:
        for quiz in db.query(Quiz).filter_by(owner_id=user_id).all():
            delete_quiz(db, quiz)
        attempt_ids = []
        for a in db.query(Attempt).filter_by(student_id=user_id).all():
            attempt_ids.append(a.attempt_id)
        delete_attempts(db, attempt_ids)
    if creator_id is not None:
        for quiz in db.query(Quiz).filter_by(created_by_id=creator_id).all():
            if db.query(QuizClass).filter_by(quiz_id=quiz.quiz_id).count() == 0:
                delete_quiz(db, quiz)
            else:
                quiz.created_by_id = None
    db.commit()
    return Response(status_code=204)
