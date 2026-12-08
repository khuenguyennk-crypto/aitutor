from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

import logic
from db import get_db
from models import ClassMember, ClassRoom, Course, MemberRequestItem
from schemas import ClassIdsIn
from security import verify_internal_key

router = APIRouter(prefix="/internal", tags=["Nội bộ"], dependencies=[Depends(verify_internal_key)])


def brief(cls: ClassRoom, course: Course = None) -> dict:
    data = {"class_id": cls.class_id, "course_id": cls.course_id, "code": cls.code, "name": cls.name,
            "status": cls.status, "teacher_id": cls.teacher_id}
    if course is not None:
        data["course_code"] = course.code
        data["course_name"] = course.name
    return data


@router.get("/access")
def access(user_id: int, role: str, course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if course is None or course.status != "ACTIVE":
        return {"exists": False, "role_in_course": "NONE", "class_ids": [], "active_class_ids": [], "classes": []}
    if role == "ADMIN":
        return {"exists": True, "role_in_course": "ADMIN", "class_ids": [], "active_class_ids": [], "classes": []}
    if role == "TEACHER":
        classes = db.query(ClassRoom).filter_by(course_id=course_id, teacher_id=user_id).all()
        role_in_course = "TEACHER" if classes else "VISITOR"
    else:
        classes = (
            db.query(ClassRoom)
            .join(ClassMember, ClassMember.class_id == ClassRoom.class_id)
            .filter(ClassRoom.course_id == course_id, ClassMember.student_id == user_id)
            .all()
        )
        role_in_course = "STUDENT" if classes else "VISITOR"
    class_ids, active_class_ids, class_list = [], [], []
    for c in classes:
        class_ids.append(c.class_id)
        if c.status == "ACTIVE":
            active_class_ids.append(c.class_id)
        class_list.append(brief(c))
    return {
        "exists": True,
        "role_in_course": role_in_course,
        "class_ids": class_ids,
        "active_class_ids": active_class_ids,
        "classes": class_list,
    }


@router.get("/courses")
def courses_info(ids: str = Query(default=""), db: Session = Depends(get_db)):
    id_list = []
    for x in ids.split(","):
        if x.strip().isdigit():
            id_list.append(int(x))
    if not id_list:
        return []
    result = []
    for c in db.query(Course).filter(Course.course_id.in_(id_list)).all():
        result.append({"course_id": c.course_id, "code": c.code, "name": c.name})
    return result


@router.get("/user-classes")
def user_classes(user_id: int, role: str = Query(default="STUDENT"), db: Session = Depends(get_db)):
    teaching, learning = [], []
    if role == "TEACHER":
        rows = (
            db.query(ClassRoom, Course)
            .join(Course, Course.course_id == ClassRoom.course_id)
            .filter(ClassRoom.teacher_id == user_id, Course.status == "ACTIVE")
            .all()
        )
        for c, crs in rows:
            teaching.append(brief(c, crs))
    elif role == "STUDENT":
        rows = (
            db.query(ClassRoom, Course)
            .join(Course, Course.course_id == ClassRoom.course_id)
            .join(ClassMember, ClassMember.class_id == ClassRoom.class_id)
            .filter(ClassMember.student_id == user_id, Course.status == "ACTIVE")
            .all()
        )
        for c, crs in rows:
            learning.append(brief(c, crs))
    return {"teaching": teaching, "learning": learning}


@router.get("/classes/{class_id}")
def get_class(class_id: int, db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    return brief(cls, db.get(Course, cls.course_id))


@router.get("/classes/{class_id}/students")
def class_students(class_id: int, db: Session = Depends(get_db)):
    student_ids = []
    for m in db.query(ClassMember).filter_by(class_id=class_id).all():
        student_ids.append(m.student_id)
    return student_ids


@router.post("/classes/check")
def check_classes(body: ClassIdsIn, db: Session = Depends(get_db)):
    if not body.class_ids:
        return []
    rows = (
        db.query(ClassRoom, Course)
        .join(Course, Course.course_id == ClassRoom.course_id)
        .filter(ClassRoom.class_id.in_(body.class_ids), Course.status == "ACTIVE")
        .all()
    )
    result = []
    for c, crs in rows:
        result.append(brief(c, crs))
    return result


@router.get("/teachers/{teacher_id}/active-classes")
def teacher_active_classes(teacher_id: int, db: Session = Depends(get_db)):
    classes = db.query(ClassRoom).filter_by(teacher_id=teacher_id, status="ACTIVE").all()
    result = []
    for c in classes:
        result.append(brief(c))
    return {"classes": result}


@router.delete("/members", status_code=204)
def remove_student_everywhere(student_id: int, db: Session = Depends(get_db)):
    class_ids = []
    for m in db.query(ClassMember).filter_by(student_id=student_id).all():
        class_ids.append(m.class_id)
    db.query(ClassMember).filter_by(student_id=student_id).delete()
    db.query(MemberRequestItem).filter_by(student_id=student_id).delete()
    db.flush()
    for class_id in class_ids:
        cls = db.get(ClassRoom, class_id)
        if cls is not None:
            logic.mark_empty_if_needed(db, cls)
    db.commit()
    return Response(status_code=204)
