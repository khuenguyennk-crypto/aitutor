from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from db import get_db
from models import ExamPeriod, ExamSession, ExamSessionClass
from security import verify_internal_key

router = APIRouter(prefix="/internal", tags=["Nội bộ"], dependencies=[Depends(verify_internal_key)])

TYPE_NAMES = {"MIDTERM": "Giữa kỳ", "FINAL": "Cuối kỳ"}


@router.get("/sessions")
def sessions(class_ids: str = Query(default=""), period_type: str = Query(default=None), db: Session = Depends(get_db)):
    ids = []
    for x in class_ids.split(","):
        if x.strip().isdigit():
            ids.append(int(x))
    if not ids:
        return []
    q = (
        db.query(ExamSessionClass, ExamSession, ExamPeriod)
        .join(ExamSession, ExamSession.session_id == ExamSessionClass.session_id)
        .join(ExamPeriod, ExamPeriod.period_id == ExamSession.period_id)
        .filter(ExamSessionClass.class_id.in_(ids))
    )
    if period_type:
        q = q.filter(ExamPeriod.exam_type == period_type)
    rows = q.order_by(ExamSession.exam_date).all()
    result = []
    for sc, s, p in rows:
        result.append({
            "session_id": s.session_id, "exam_date": s.exam_date.isoformat(), "class_id": sc.class_id,
            "course_id": sc.course_id, "period_id": p.period_id, "exam_type": p.exam_type, "semester": p.semester,
            "period_name": p.name or f"{TYPE_NAMES.get(p.exam_type, p.exam_type)} {p.semester}",
            "period_created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return result


@router.delete("/sessions", status_code=204)
def delete_sessions(course_id: int = Query(default=None), class_id: int = Query(default=None), db: Session = Depends(get_db)):
    q = db.query(ExamSessionClass)
    if course_id is not None:
        q = q.filter(ExamSessionClass.course_id == course_id)
    elif class_id is not None:
        q = q.filter(ExamSessionClass.class_id == class_id)
    else:
        return Response(status_code=204)
    session_ids = set()
    for r in q.all():
        session_ids.add(r.session_id)
    q.delete(synchronize_session=False)
    db.flush()
    for sid in session_ids:
        if db.query(ExamSessionClass).filter_by(session_id=sid).count() == 0:
            s = db.get(ExamSession, sid)
            if s is not None:
                db.delete(s)
    db.commit()
    return Response(status_code=204)
