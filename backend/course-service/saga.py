import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

import clients
from db import SessionLocal
from http_client import ServiceError
from models import Course

logger = logging.getLogger("saga")

STUCK_AFTER_SECONDS = 60


def mark_course_deleting(db: Session, course_id: int) -> bool:
    changed = (
        db.query(Course)
        .filter(Course.course_id == course_id, Course.status == "ACTIVE")
        .update({"status": "DELETING", "updated_at": datetime.now()}, synchronize_session=False)
    )
    db.commit()
    return changed == 1


def run_delete_course(db: Session, course_id: int) -> str:
    course = db.get(Course, course_id)
    if course is None:
        return "DELETED"
    if course.status != "DELETING":
        return course.status
    db.rollback()

    try:
        clients.cleanup_course(course_id)
    except ServiceError as exc:
        logger.warning("Chưa dọn xong dữ liệu của môn %s: %s", course_id, exc)
        return "DELETING"

    db.query(Course).filter(Course.course_id == course_id, Course.status == "DELETING").delete(synchronize_session=False)
    db.commit()
    return "DELETED"


def retry_stuck_courses() -> int:
    db = SessionLocal()
    try:
        cutoff = datetime.now() - timedelta(seconds=STUCK_AFTER_SECONDS)
        stuck = db.query(Course).filter(Course.status == "DELETING", Course.updated_at < cutoff).all()
        course_ids = []
        for course in stuck:
            course_ids.append(course.course_id)
        db.rollback()

        for course_id in course_ids:
            result = run_delete_course(db, course_id)
            if result == "DELETING":
                db.query(Course).filter(Course.course_id == course_id).update(
                    {"updated_at": datetime.now()}, synchronize_session=False
                )
                db.commit()
        return len(course_ids)
    finally:
        db.close()
