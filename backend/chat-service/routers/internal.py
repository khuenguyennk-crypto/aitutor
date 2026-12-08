from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from db import get_db
from models import Conversation
from security import verify_internal_key

router = APIRouter(prefix="/internal", tags=["Nội bộ"], dependencies=[Depends(verify_internal_key)])


@router.delete("/conversations", status_code=204)
def delete_conversations(course_id: int = Query(default=None), user_id: int = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(Conversation)
    if course_id is not None:
        q = q.filter(Conversation.course_id == course_id)
    elif user_id is not None:
        q = q.filter(Conversation.user_id == user_id)
    else:
        return Response(status_code=204)
    for conv in q.all():
        db.delete(conv)
    db.commit()
    return Response(status_code=204)
