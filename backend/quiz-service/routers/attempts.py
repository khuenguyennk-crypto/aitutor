from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from common import get_quiz, question_to_dict
from db import get_db
from models import Attempt, AttemptAnswer, Question
from routers.quizzes import check_student_can_take
from security import CurrentUser, fail, get_current_user

router = APIRouter(tags=["Làm quiz"])


class AnswerIn(BaseModel):
    question_id: int
    chosen: int | None = None


def get_my_attempt(db: Session, attempt_id: int, user: CurrentUser) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    if attempt is None or attempt.student_id != user.id:
        fail(404, "ATTEMPT_NOT_FOUND", "Không tìm thấy bài làm")
    return attempt


def attempt_detail(db: Session, attempt: Attempt) -> dict:
    quiz = get_quiz(db, attempt.quiz_id)
    questions = db.query(Question).filter_by(quiz_id=quiz.quiz_id).order_by(Question.order_index).all()
    answers = {}
    for a in db.query(AttemptAnswer).filter_by(attempt_id=attempt.attempt_id).all():
        answers[a.question_id] = a
    done = attempt.status == "SUBMITTED"
    items = []
    for q in questions:
        item = question_to_dict(q, with_answer=done)
        a = answers.get(q.question_id)
        item["chosen"] = a.chosen if a else None
        if done:
            item["is_correct"] = bool(a and a.is_correct)
            item.pop("source_text", None)
        items.append(item)
    return {
        "attempt_id": attempt.attempt_id,
        "quiz_id": quiz.quiz_id,
        "quiz_title": quiz.title,
        "kind": quiz.kind,
        "status": attempt.status,
        "score": attempt.score,
        "total": attempt.total,
        "started_at": attempt.started_at.isoformat() if attempt.started_at else None,
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "questions": items,
    }


@router.post("/api/quizzes/{quiz_id}/start/")
def start_attempt(quiz_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    quiz = get_quiz(db, quiz_id)
    class_id = check_student_can_take(db, quiz, user)
    current = db.query(Attempt).filter_by(quiz_id=quiz_id, student_id=user.id, status="IN_PROGRESS").first()
    if current is not None:
        return attempt_detail(db, current)

    questions = db.query(Question).filter_by(quiz_id=quiz_id).all()
    if not questions:
        fail(400, "NO_QUESTION", "Quiz chưa có câu hỏi")
    attempt = Attempt(quiz_id=quiz_id, student_id=user.id, class_id=class_id, status="IN_PROGRESS", total=len(questions))
    db.add(attempt)
    db.flush()
    for q in questions:
        db.add(AttemptAnswer(attempt_id=attempt.attempt_id, question_id=q.question_id))
    db.commit()
    db.refresh(attempt)
    return attempt_detail(db, attempt)


@router.get("/api/quizzes/{quiz_id}/my-attempts/")
def my_attempts(quiz_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Attempt).filter_by(quiz_id=quiz_id, student_id=user.id).order_by(Attempt.started_at.desc()).all()
    result = []
    for a in rows:
        result.append({"attempt_id": a.attempt_id, "status": a.status, "score": a.score, "total": a.total,
                       "started_at": a.started_at.isoformat() if a.started_at else None,
                       "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None})
    return result


@router.get("/api/quiz-attempts/{attempt_id}/")
def get_attempt(attempt_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    return attempt_detail(db, get_my_attempt(db, attempt_id, user))


@router.patch("/api/quiz-attempts/{attempt_id}/answer/")
def save_answer(attempt_id: int, body: AnswerIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    attempt = get_my_attempt(db, attempt_id, user)
    if attempt.status != "IN_PROGRESS":
        fail(409, "ALREADY_SUBMITTED", "Bài đã nộp, không sửa đáp án được")
    row = db.query(AttemptAnswer).filter_by(attempt_id=attempt_id, question_id=body.question_id).first()
    if row is None:
        fail(404, "QUESTION_NOT_FOUND", "Câu hỏi không thuộc bài làm này")
    row.chosen = body.chosen
    row.updated_at = datetime.now()
    db.commit()
    return {"saved": True}


@router.post("/api/quiz-attempts/{attempt_id}/submit/")
def submit_attempt(attempt_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    attempt = get_my_attempt(db, attempt_id, user)
    if attempt.status != "IN_PROGRESS":
        fail(409, "ALREADY_SUBMITTED", "Bài đã nộp")
    questions = {}
    for q in db.query(Question).filter_by(quiz_id=attempt.quiz_id).all():
        questions[q.question_id] = q
    score = 0
    for row in db.query(AttemptAnswer).filter_by(attempt_id=attempt_id).all():
        q = questions.get(row.question_id)
        row.is_correct = q is not None and row.chosen is not None and row.chosen == q.answer
        if row.is_correct:
            score += 1
    attempt.score = score
    attempt.status = "SUBMITTED"
    attempt.submitted_at = datetime.now()
    db.commit()
    return attempt_detail(db, attempt)

