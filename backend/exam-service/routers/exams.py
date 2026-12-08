from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

import clients
from db import get_db
from http_client import ServiceError, raise_service_error
from models import ExamPeriod, ExamSession, ExamSessionClass
from security import CurrentUser, fail, get_current_user, require_admin

router = APIRouter(prefix="/api/exams", tags=["Lịch thi"])

MAX_PERIODS = 4
TYPE_NAMES = {"MIDTERM": "Giữa kỳ", "FINAL": "Cuối kỳ"}


class PeriodIn(BaseModel):
    exam_type: str
    semester: str
    name: str = ""
    confirm: bool = False


class PeriodUpdate(BaseModel):
    exam_type: str | None = None
    semester: str | None = None
    name: str | None = None


class SessionIn(BaseModel):
    period: int
    exam_date: date
    class_ids: list[int]
    course_ids: list[int] = []


class SessionUpdate(BaseModel):
    exam_date: date | None = None
    class_ids: list[int] | None = None
    course_ids: list[int] = []


def period_to_dict(p: ExamPeriod) -> dict:
    return {"period_id": p.period_id, "exam_type": p.exam_type, "semester": p.semester,
            "name": p.name or f"{TYPE_NAMES.get(p.exam_type, p.exam_type)} {p.semester}",
            "created_at": p.created_at.isoformat() if p.created_at else None}


def get_period(db: Session, period_id: int) -> ExamPeriod:
    p = db.get(ExamPeriod, period_id)
    if p is None:
        fail(404, "PERIOD_NOT_FOUND", "Không tìm thấy kỳ thi")
    return p


@router.get("/periods/")
def list_periods(user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    result = []
    for p in db.query(ExamPeriod).order_by(ExamPeriod.created_at.desc()).all():
        result.append(period_to_dict(p))
    return result


@router.post("/periods/", status_code=201)
def create_period(body: PeriodIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    if body.exam_type not in TYPE_NAMES:
        fail(400, "INVALID_TYPE", "Loại kỳ thi phải là giữa kỳ hoặc cuối kỳ")
    semester = body.semester.strip()
    if not semester:
        fail(400, "INVALID_SEMESTER", "Phải nhập học kỳ")
    if db.query(ExamPeriod).filter_by(exam_type=body.exam_type, semester=semester).first():
        fail(409, "PERIOD_EXISTS", "Kỳ thi cùng loại và học kỳ đã có")

    periods = db.query(ExamPeriod).order_by(ExamPeriod.created_at).all()
    if len(periods) >= MAX_PERIODS:
        oldest = periods[0]
        if not body.confirm:
            fail(409, "PERIOD_LIMIT",
                 f"Kỳ thi cũ nhất ({period_to_dict(oldest)['name']}) và các đợt thi của kỳ đó sẽ bị xoá.",
                 oldest=period_to_dict(oldest))
        db.delete(oldest)

    period = ExamPeriod(exam_type=body.exam_type, semester=semester,
                        name=body.name.strip() or f"{TYPE_NAMES[body.exam_type]} {semester}")
    db.add(period)
    db.commit()
    db.refresh(period)
    return period_to_dict(period)


@router.patch("/periods/{period_id}/")
def update_period(period_id: int, body: PeriodUpdate, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    p = get_period(db, period_id)
    if body.exam_type is not None:
        if body.exam_type not in TYPE_NAMES:
            fail(400, "INVALID_TYPE", "Loại kỳ thi không hợp lệ")
        p.exam_type = body.exam_type
    if body.semester is not None:
        p.semester = body.semester.strip()
    if body.name is not None:
        p.name = body.name.strip()
    db.commit()
    return period_to_dict(p)


@router.delete("/periods/{period_id}/", status_code=204)
def delete_period(period_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    db.delete(get_period(db, period_id))
    db.commit()
    return Response(status_code=204)


def validate_classes(db: Session, period_id: int, class_ids: list, course_ids: list, exclude_session: int = None) -> dict:
    if not class_ids:
        fail(400, "NO_CLASS", "Đợt thi phải có ít nhất 1 lớp")
    try:
        info = clients.classes_info(class_ids)
    except ServiceError as exc:
        raise_service_error(exc)
    for cid in class_ids:
        if cid not in info:
            fail(400, "CLASS_NOT_FOUND", f"Không tìm thấy lớp {cid}")
        if course_ids and info[cid]["course_id"] not in course_ids:
            fail(400, "CLASS_NOT_IN_COURSE", f"Lớp {info[cid]['code']} không thuộc môn đã chọn")
    q = (
        db.query(ExamSessionClass)
        .join(ExamSession, ExamSession.session_id == ExamSessionClass.session_id)
        .filter(ExamSession.period_id == period_id, ExamSessionClass.class_id.in_(class_ids))
    )
    if exclude_session:
        q = q.filter(ExamSession.session_id != exclude_session)
    taken = q.first()
    if taken:
        fail(409, "CLASS_HAS_SESSION", f"Lớp {info[taken.class_id]['code']} đã có đợt thi trong kỳ này")
    return info


def session_to_dict(s: ExamSession, rows: list, info: dict) -> dict:
    classes = []
    for r in rows:
        c = info.get(r.class_id, {})
        classes.append({"class_id": r.class_id, "course_id": r.course_id,
                        "class_code": c.get("code"), "course_code": c.get("course_code"),
                        "course_name": c.get("course_name")})
    return {
        "session_id": s.session_id,
        "period_id": s.period_id,
        "exam_date": s.exam_date.isoformat(),
        "classes": classes,
    }


def sessions_with_classes(db: Session, sessions: list) -> list:
    session_ids = []
    for s in sessions:
        session_ids.append(s.session_id)
    rows = db.query(ExamSessionClass).filter(ExamSessionClass.session_id.in_(session_ids or [0])).all()
    class_ids = []
    for r in rows:
        class_ids.append(r.class_id)
    try:
        info = clients.classes_info(class_ids)
    except ServiceError:
        info = {}
    result = []
    for s in sessions:
        own_rows = []
        for r in rows:
            if r.session_id == s.session_id:
                own_rows.append(r)
        result.append(session_to_dict(s, own_rows, info))
    return result


@router.get("/sessions/")
def list_sessions(period: int, course: int = Query(default=None), admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    q = db.query(ExamSession).filter(ExamSession.period_id == period)
    if course:
        q = q.join(ExamSessionClass, ExamSessionClass.session_id == ExamSession.session_id).filter(ExamSessionClass.course_id == course).distinct()
    return sessions_with_classes(db, q.order_by(ExamSession.exam_date).all())


@router.post("/sessions/", status_code=201)
def create_session(body: SessionIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    get_period(db, body.period)
    class_ids = sorted(set(body.class_ids))
    info = validate_classes(db, body.period, class_ids, body.course_ids)
    session = ExamSession(period_id=body.period, exam_date=body.exam_date)
    db.add(session)
    db.flush()
    for cid in class_ids:
        db.add(ExamSessionClass(session_id=session.session_id, class_id=cid, course_id=info[cid]["course_id"]))
    db.commit()
    return sessions_with_classes(db, [session])[0]


@router.patch("/sessions/{session_id}/")
def update_session(session_id: int, body: SessionUpdate, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    session = db.get(ExamSession, session_id)
    if session is None:
        fail(404, "SESSION_NOT_FOUND", "Không tìm thấy đợt thi")
    if body.exam_date is not None:
        session.exam_date = body.exam_date
    if body.class_ids is not None:
        class_ids = sorted(set(body.class_ids))
        info = validate_classes(db, session.period_id, class_ids, body.course_ids, exclude_session=session_id)
        db.query(ExamSessionClass).filter_by(session_id=session_id).delete()
        for cid in class_ids:
            db.add(ExamSessionClass(session_id=session_id, class_id=cid, course_id=info[cid]["course_id"]))
    db.commit()
    return sessions_with_classes(db, [session])[0]


@router.delete("/sessions/{session_id}/", status_code=204)
def delete_session(session_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    session = db.get(ExamSession, session_id)
    if session is None:
        fail(404, "SESSION_NOT_FOUND", "Không tìm thấy đợt thi")
    db.delete(session)
    db.commit()
    return Response(status_code=204)


@router.get("/calendar/")
def calendar(
    period: int,
    date_from: date = Query(default=None, alias="from"),
    date_to: date = Query(default=None, alias="to"),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_period(db, period)
    q = (
        db.query(ExamSession, ExamSessionClass)
        .join(ExamSessionClass, ExamSessionClass.session_id == ExamSession.session_id)
        .filter(ExamSession.period_id == period)
    )
    if not user.is_admin:
        try:
            my = clients.user_classes(user)
        except ServiceError as exc:
            raise_service_error(exc)
        mine = []
        for c in my["teaching"] + my["learning"]:
            mine.append(c["class_id"])
        q = q.filter(ExamSessionClass.class_id.in_(mine or [0]))
    if date_from:
        q = q.filter(ExamSession.exam_date >= date_from)
    if date_to:
        q = q.filter(ExamSession.exam_date <= date_to)
    rows = q.order_by(ExamSession.exam_date).all()
    try:
        class_ids = []
        for _, r in rows:
            class_ids.append(r.class_id)
        info = clients.classes_info(class_ids)
    except ServiceError:
        info = {}

    days = {}
    for s, r in rows:
        c = info.get(r.class_id, {})
        days.setdefault(s.exam_date.isoformat(), []).append(
            {"session_id": s.session_id, "class_id": r.class_id, "class_code": c.get("code"),
             "course_code": c.get("course_code"), "course_name": c.get("course_name")})
    result = []
    for d, items in days.items():
        result.append({"date": d, "items": items})
    return result
