import json
import os

from sqlalchemy.orm import Session

import clients
from http_client import ServiceError, raise_service_error
from models import Attempt, AttemptAnswer, Question, Quiz, QuizClass
from security import CurrentUser, fail

IMAGE_DIR = "quiz_images"

FULL = "FULL"
PARTIAL = "PARTIAL"
NONE = "NONE"


def get_quiz(db: Session, quiz_id: int) -> Quiz:
    quiz = db.get(Quiz, quiz_id)
    if quiz is None:
        fail(404, "QUIZ_NOT_FOUND", "Không tìm thấy quiz")
    return quiz


def linked_class_ids(db: Session, quiz_id: int) -> list:
    class_ids = []
    for r in db.query(QuizClass).filter_by(quiz_id=quiz_id).all():
        class_ids.append(r.class_id)
    return class_ids


def access(user: CurrentUser, course_id: int) -> dict:
    try:
        return clients.access(user.id, user.role, course_id)
    except ServiceError as exc:
        raise_service_error(exc)


def manage_level(quiz: Quiz, user: CurrentUser, linked: list, teaching_ids: set) -> str:
    if quiz.kind != "TEACHER":
        return NONE
    if user.is_admin:
        return FULL
    if not user.is_teacher:
        return NONE
    if not linked:
        return FULL if quiz.created_by_id == user.id else NONE
    mine = []
    for c in linked:
        if c in teaching_ids:
            mine.append(c)
    if len(mine) == len(linked):
        return FULL
    return PARTIAL if mine else NONE


def level_of(db: Session, quiz: Quiz, user: CurrentUser) -> str:
    if quiz.kind != "TEACHER":
        return NONE
    if user.is_admin:
        return FULL
    if not user.is_teacher:
        return NONE
    teaching = set(access(user, quiz.course_id)["class_ids"])
    return manage_level(quiz, user, linked_class_ids(db, quiz.quiz_id), teaching)


def has_attempts(db: Session, quiz_id: int) -> bool:
    return db.query(Attempt).filter_by(quiz_id=quiz_id).first() is not None


def delete_attempts(db: Session, attempt_ids: list):
    if not attempt_ids:
        return
    db.query(AttemptAnswer).filter(AttemptAnswer.attempt_id.in_(attempt_ids)).delete(synchronize_session=False)
    db.query(Attempt).filter(Attempt.attempt_id.in_(attempt_ids)).delete(synchronize_session=False)


def remove_image(name: str):
    if name:
        path = os.path.join(IMAGE_DIR, os.path.basename(name))
        if os.path.exists(path):
            os.remove(path)


def delete_quiz(db: Session, quiz: Quiz):
    attempt_ids = []
    for a in db.query(Attempt).filter_by(quiz_id=quiz.quiz_id).all():
        attempt_ids.append(a.attempt_id)
    delete_attempts(db, attempt_ids)
    for q in db.query(Question).filter_by(quiz_id=quiz.quiz_id).all():
        remove_image(q.image_path)
    db.delete(quiz)


def question_to_dict(q: Question, with_answer: bool) -> dict:
    data = {
        "question_id": q.question_id,
        "order_index": q.order_index,
        "text": q.text,
        "options": json.loads(q.options),
        "image_path": q.image_path,
    }
    if with_answer:
        data.update(answer=q.answer, explanation=q.explanation, source_chunk_id=q.source_chunk_id,
                    source_label=q.source_label, source_text=q.source_text, evidence_text=q.evidence_text)
    return data


def quiz_to_dict(quiz: Quiz, question_count: int, classes: list = None) -> dict:
    return {
        "quiz_id": quiz.quiz_id,
        "course_id": quiz.course_id,
        "kind": quiz.kind,
        "title": quiz.title,
        "scope": quiz.scope,
        "is_public": quiz.is_public,
        "created_by_name": quiz.created_by_name,
        "question_count": question_count,
        "classes": classes or [],
        "created_at": quiz.created_at.isoformat() if quiz.created_at else None,
    }
