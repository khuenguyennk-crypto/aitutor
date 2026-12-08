import json

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

import clients
from db import get_db
from http_client import ServiceError, raise_service_error
from models import Conversation, Message
from security import CurrentUser, fail, get_current_user

router = APIRouter(prefix="/api/chat/conversations", tags=["Hội thoại"])


class ConversationIn(BaseModel):
    course_id: int


def conv_to_dict(c: Conversation, courses: dict) -> dict:
    course = courses.get(c.course_id, {})
    return {
        "conversation_id": c.conversation_id,
        "course_id": c.course_id,
        "course_code": course.get("code"),
        "course_name": course.get("name"),
        "title": c.title,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def get_own(db: Session, conversation_id: int, user: CurrentUser) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None or conv.user_id != user.id:
        fail(404, "CONVERSATION_NOT_FOUND", "Không tìm thấy hội thoại")
    return conv


@router.get("/")
def list_conversations(course: int = Query(default=None), user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Conversation).filter(Conversation.user_id == user.id)
    if course:
        q = q.filter(Conversation.course_id == course)
    convs = q.order_by(Conversation.updated_at.desc()).all()
    try:
        course_ids = set()
        for c in convs:
            course_ids.add(c.course_id)
        courses = clients.courses_info(course_ids)
    except ServiceError:
        courses = {}
    result = []
    for c in convs:
        result.append(conv_to_dict(c, courses))
    return result


@router.post("/", status_code=201)
def create_conversation(body: ConversationIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        acc = clients.access(user.id, user.role, body.course_id)
    except ServiceError as exc:
        raise_service_error(exc)
    if not acc["exists"]:
        fail(404, "COURSE_NOT_FOUND", "Không tìm thấy môn học")
    conv = Conversation(user_id=user.id, course_id=body.course_id)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv_to_dict(conv, {})


@router.delete("/{conversation_id}/", status_code=204)
def delete_conversation(conversation_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(get_own(db, conversation_id, user))
    db.commit()
    return Response(status_code=204)


@router.get("/{conversation_id}/messages/")
def list_messages(conversation_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    conv = get_own(db, conversation_id, user)
    messages = db.query(Message).filter_by(conversation_id=conv.conversation_id).order_by(Message.message_id).all()
    try:
        course = clients.courses_info([conv.course_id]).get(conv.course_id, {})
    except ServiceError:
        course = {}
    items = []
    for m in messages:
        items.append({"message_id": m.message_id, "role": m.role, "content": m.content,
                      "sources": json.loads(m.sources) if m.sources else [], "quiz_id": m.quiz_id,
                      "created_at": m.created_at.isoformat() if m.created_at else None})
    return {
        "conversation": conv_to_dict(conv, {conv.course_id: course}),
        "messages": items,
    }
