import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

import clients
from db import SessionLocal
from http_client import ServiceError
from models import User

logger = logging.getLogger("saga")

STUCK_AFTER_SECONDS = 60


def mark_user_deleting(db: Session, user_id: int) -> bool:
    changed = (
        db.query(User)
        .filter(User.user_id == user_id, User.status == "ACTIVE")
        .update({"status": "DELETING", "updated_at": datetime.now()}, synchronize_session=False)
    )
    db.commit()
    return changed == 1


def cleanup_other_services(user_id: int, role: str):
    if role == "TEACHER":
        clients.cleanup_teacher(user_id)
    elif role == "STUDENT":
        clients.cleanup_student(user_id)
    else:
        clients.cleanup_admin(user_id)


def run_delete_user(db: Session, user_id: int) -> str:
    user = db.get(User, user_id)
    if user is None:
        return "DELETED"
    if user.status != "DELETING":
        return user.status
    role = user.role
    db.rollback()

    try:
        cleanup_other_services(user_id, role)
    except ServiceError as exc:
        logger.warning("Chưa dọn xong dữ liệu của người dùng %s: %s", user_id, exc)
        return "DELETING"

    db.query(User).filter(User.user_id == user_id, User.status == "DELETING").delete(synchronize_session=False)
    db.commit()
    return "DELETED"


def retry_stuck_users() -> int:
    db = SessionLocal()
    try:
        cutoff = datetime.now() - timedelta(seconds=STUCK_AFTER_SECONDS)
        stuck = db.query(User).filter(User.status == "DELETING", User.updated_at < cutoff).all()
        user_ids = []
        for user in stuck:
            user_ids.append(user.user_id)
        db.rollback()

        for user_id in user_ids:
            result = run_delete_user(db, user_id)
            if result == "DELETING":
                db.query(User).filter(User.user_id == user_id).update(
                    {"updated_at": datetime.now()}, synchronize_session=False
                )
                db.commit()
        return len(user_ids)
    finally:
        db.close()
