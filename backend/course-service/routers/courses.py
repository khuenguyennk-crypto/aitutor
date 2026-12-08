from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

import saga
from db import get_db
from excel import make_template, read_rows
from logic import get_course
from models import ClassMember, ClassRoom, Course
from schemas import CourseIn, CourseUpdate
from security import CurrentUser, fail, get_current_user, require_admin

router = APIRouter(prefix="/api/courses", tags=["Môn học"])

COURSE_HEADERS = ["mã môn", "tên môn"]


def my_course_ids(db: Session, user: CurrentUser) -> set:
    if user.is_teacher:
        rows = db.query(ClassRoom.course_id).filter(ClassRoom.teacher_id == user.id).all()
    elif user.is_student:
        rows = (
            db.query(ClassRoom.course_id)
            .join(ClassMember, ClassMember.class_id == ClassRoom.class_id)
            .filter(ClassMember.student_id == user.id)
            .all()
        )
    else:
        rows = []
    course_ids = set()
    for r in rows:
        course_ids.add(r[0])
    return course_ids


def course_to_dict(course: Course, class_count: int, student_count: int, mine: bool) -> dict:
    return {
        "course_id": course.course_id,
        "code": course.code,
        "name": course.name,
        "description": course.description,
        "status": course.status,
        "class_count": class_count,
        "student_count": student_count,
        "is_mine": mine,
    }


@router.get("/")
def list_courses(
    search: str = Query(default=None),
    mine: bool = Query(default=False),
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Course)
    if not user.is_admin:
        q = q.filter(Course.status == "ACTIVE")
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(Course.code.ilike(like), Course.name.ilike(like)))
    courses = q.order_by(Course.code).all()

    class_counts = dict(db.query(ClassRoom.course_id, func.count(ClassRoom.class_id)).group_by(ClassRoom.course_id).all())
    student_counts = dict(
        db.query(ClassRoom.course_id, func.count(func.distinct(ClassMember.student_id)))
        .join(ClassMember, ClassMember.class_id == ClassRoom.class_id)
        .group_by(ClassRoom.course_id)
        .all()
    )
    mine_ids = my_course_ids(db, user)
    result = []
    for c in courses:
        is_mine = c.course_id in mine_ids
        if mine and not is_mine:
            continue
        result.append(course_to_dict(c, class_counts.get(c.course_id, 0), student_counts.get(c.course_id, 0), is_mine))
    return result


@router.post("/", status_code=201)
def create_course(body: CourseIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    code = body.code.strip()
    if not code or not body.name.strip():
        fail(400, "INVALID_COURSE", "Phải có mã môn và tên môn")
    if db.query(Course).filter(Course.code == code).first():
        fail(409, "COURSE_CODE_EXISTS", "Mã môn đã tồn tại")
    course = Course(code=code, name=body.name.strip(), description=body.description)
    db.add(course)
    db.commit()
    db.refresh(course)
    return course_to_dict(course, 0, 0, False)


@router.get("/import/template/")
def course_template(admin: CurrentUser = Depends(require_admin)):
    return Response(
        content=make_template(COURSE_HEADERS),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="mau_mon_hoc.xlsx"'},
    )


@router.post("/import/")
async def import_courses(file: UploadFile = File(...), admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    rows = read_rows(await file.read(), COURSE_HEADERS)
    report = {"created": 0, "updated": 0, "skipped": 0, "errors": []}
    for line, row in rows:
        code, name = row["mã môn"], row["tên môn"]
        if not code or not name:
            report["errors"].append({"row": line, "message": "Thiếu mã môn hoặc tên môn"})
            continue
        course = db.query(Course).filter(Course.code == code).first()
        if course is None:
            db.add(Course(code=code, name=name))
            report["created"] += 1
        elif course.status == "DELETING":
            report["errors"].append({"row": line, "message": f"Môn {code} đang được xoá"})
            continue
        elif course.name == name:
            report["skipped"] += 1
        else:
            course.name = name
            report["updated"] += 1
        db.commit()
    return report


@router.patch("/{course_id}/")
def update_course(course_id: int, body: CourseUpdate, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    course = get_course(db, course_id)
    if body.code is not None and body.code.strip() != course.code:
        if db.query(Course).filter(Course.code == body.code.strip()).first():
            fail(409, "COURSE_CODE_EXISTS", "Mã môn đã tồn tại")
        course.code = body.code.strip()
    if body.name is not None:
        course.name = body.name.strip()
    if body.description is not None:
        course.description = body.description
    db.commit()
    return course_to_dict(course, 0, 0, False)


@router.delete("/{course_id}/", status_code=204)
def delete_course(course_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    if db.get(Course, course_id) is None:
        fail(404, "COURSE_NOT_FOUND", "Không tìm thấy môn học")
    saga.mark_course_deleting(db, course_id)
    if saga.run_delete_course(db, course_id) == "DELETED":
        return Response(status_code=204)
    return JSONResponse(
        status_code=202,
        content={"course_id": course_id, "status": "DELETING",
                 "message": "Môn đang được xoá. Một số dịch vụ chưa phản hồi, hệ thống sẽ tự hoàn tất."},
    )
