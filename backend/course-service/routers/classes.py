from datetime import datetime

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

import clients
import logic
from db import get_db
from excel import make_template, read_rows
from http_client import ServiceError, raise_service_error
from models import ClassMember, ClassRoom, Course
from schemas import AddMembersIn, ClassIn, ClassUpdate, CodesIn, MoveIn, TransferIn
from security import CurrentUser, fail, get_current_user, require_admin

router = APIRouter(tags=["Lớp học phần"])

CLASS_HEADERS = ["mã lớp", "email GV", "tên lớp", "học kỳ"]
MEMBER_HEADERS = ["MSSV"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def check_teacher(teacher_id: int) -> dict:
    users = clients.users_by_ids([teacher_id])
    teacher = users.get(teacher_id)
    if teacher is None or teacher["role"] != "TEACHER":
        fail(400, "NOT_A_TEACHER", "Người được chọn không có vai trò Giáo viên")
    return teacher


def student_counts(db: Session, class_ids: list) -> dict:
    if not class_ids:
        return {}
    rows = (
        db.query(ClassMember.class_id, func.count(ClassMember.member_id))
        .filter(ClassMember.class_id.in_(class_ids))
        .group_by(ClassMember.class_id)
        .all()
    )
    return dict(rows)


@router.get("/api/classes/")
def list_classes(course: int = Query(default=None), user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(ClassRoom).join(Course, Course.course_id == ClassRoom.course_id).filter(Course.status == "ACTIVE")
    if course:
        q = q.filter(ClassRoom.course_id == course)
    if user.is_teacher:
        q = q.filter(ClassRoom.teacher_id == user.id)
    elif user.is_student:
        q = q.join(ClassMember, ClassMember.class_id == ClassRoom.class_id).filter(ClassMember.student_id == user.id)
    classes = q.order_by(ClassRoom.code).all()

    course_ids, teacher_ids, class_ids = set(), [], []
    for c in classes:
        course_ids.add(c.course_id)
        teacher_ids.append(c.teacher_id)
        class_ids.append(c.class_id)
    courses = {}
    if classes:
        for course_row in db.query(Course).filter(Course.course_id.in_(list(course_ids))).all():
            courses[course_row.course_id] = course_row
    try:
        teachers = clients.users_by_ids(teacher_ids)
    except ServiceError:
        teachers = {}
    counts = student_counts(db, class_ids)
    result = []
    for c in classes:
        result.append(logic.class_to_dict(c, courses.get(c.course_id), teachers.get(c.teacher_id, {}), counts.get(c.class_id, 0)))
    return result


@router.post("/api/classes/", status_code=201)
def create_class(body: ClassIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    course = logic.get_course(db, body.course)
    code = body.code.strip()
    if not code:
        fail(400, "INVALID_CLASS", "Phải có mã lớp")
    if db.query(ClassRoom).filter(ClassRoom.code == code).first():
        fail(409, "CLASS_CODE_EXISTS", "Mã lớp đã tồn tại")
    try:
        teacher = check_teacher(body.teacher)
    except ServiceError as exc:
        raise_service_error(exc)
    cls = ClassRoom(course_id=course.course_id, code=code, name=body.name, semester=body.semester, teacher_id=body.teacher)
    db.add(cls)
    db.commit()
    db.refresh(cls)
    return logic.class_to_dict(cls, course, teacher, 0)


@router.patch("/api/classes/{class_id}/")
def update_class(class_id: int, body: ClassUpdate, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    if body.code is not None and body.code.strip() != cls.code:
        if db.query(ClassRoom).filter(ClassRoom.code == body.code.strip()).first():
            fail(409, "CLASS_CODE_EXISTS", "Mã lớp đã tồn tại")
        cls.code = body.code.strip()
    if body.name is not None:
        cls.name = body.name
    if body.semester is not None:
        cls.semester = body.semester
    db.commit()
    return logic.class_to_dict(cls)


@router.delete("/api/classes/{class_id}/", status_code=204)
def delete_class(class_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    if cls.status != "ENDED":
        fail(400, "CLASS_ACTIVE", "Lớp đang dạy, phải kết thúc trước khi xoá")
    try:
        logic.delete_class(db, cls)
    except ServiceError:
        fail(503, "CLEANUP_FAILED", "Chưa dọn được dữ liệu của lớp. Thử lại sau.")
    return Response(status_code=204)


@router.post("/api/classes/{class_id}/transfer")
def transfer_class(class_id: int, body: TransferIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    logic.require_active(cls)
    try:
        teacher = check_teacher(body.teacher)
    except ServiceError as exc:
        raise_service_error(exc)
    cls.teacher_id = body.teacher
    db.commit()
    return logic.class_to_dict(cls, None, teacher)


@router.post("/api/classes/{class_id}/end")
def end_class(class_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    logic.require_active(cls)
    cls.status = "ENDED"
    cls.ended_at = datetime.now()
    db.flush()
    logic.mark_empty_if_needed(db, cls)
    db.commit()
    return logic.class_to_dict(cls)


@router.get("/api/classes/{class_id}/members")
def list_members(class_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    logic.check_admin_or_teacher(user, cls)
    ids = []
    for m in db.query(ClassMember).filter_by(class_id=class_id).all():
        ids.append(m.student_id)
    try:
        users = clients.users_by_ids(ids)
    except ServiceError as exc:
        raise_service_error(exc)
    rows = []
    for sid in ids:
        u = users.get(sid, {})
        rows.append({"student_id": sid, "student_code": u.get("student_code"), "full_name": u.get("full_name"), "email": u.get("email")})
    rows.sort(key=lambda r: r["student_code"] or "")
    return rows


@router.post("/api/classes/{class_id}/students/lookup")
def lookup_students(class_id: int, body: CodesIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    logic.check_admin_or_teacher(user, cls)
    try:
        return logic.lookup_codes(db, cls, body.student_codes)
    except ServiceError as exc:
        raise_service_error(exc)


@router.post("/api/classes/{class_id}/members")
def add_members(class_id: int, body: AddMembersIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    logic.require_active(cls)
    try:
        rows = logic.lookup_codes(db, cls, body.student_codes)
    except ServiceError as exc:
        raise_service_error(exc)
    bad = []
    for r in rows:
        if r["status"] == "not_found":
            bad.append(r)
    if bad:
        fail(400, "STUDENT_NOT_FOUND", "Có MSSV không tồn tại", rows=bad)
    students = []
    for r in rows:
        if r["status"] != "in_class":
            students.append({"user_id": r["user_id"], "student_code": r["student_code"], "full_name": r["full_name"]})
    added = logic.add_students(db, cls, students, body.move)
    db.commit()
    return {"added": added}


@router.post("/api/classes/{class_id}/members/{student_id}/move")
def move_member(class_id: int, student_id: int, body: MoveIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    target = logic.get_class(db, body.target_class)
    if target.course_id != cls.course_id:
        fail(400, "DIFFERENT_COURSE", "Lớp đích phải cùng môn")
    logic.require_active(target)
    if not logic.is_member(db, class_id, student_id):
        fail(404, "MEMBER_NOT_FOUND", "SV không thuộc lớp này")
    logic.remove_student(db, cls, student_id)
    if not logic.is_member(db, target.class_id, student_id):
        db.add(ClassMember(class_id=target.class_id, student_id=student_id))
    db.commit()
    return {"moved": True}


@router.delete("/api/classes/{class_id}/members/{student_id}", status_code=204)
def remove_member(class_id: int, student_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    logic.remove_student(db, cls, student_id)
    db.commit()
    return Response(status_code=204)


@router.get("/api/courses/{course_id}/classes/import/template/")
def class_template(course_id: int, admin: CurrentUser = Depends(require_admin)):
    return Response(content=make_template(CLASS_HEADERS), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="mau_lop.xlsx"'})


@router.post("/api/courses/{course_id}/classes/import/")
async def import_classes(course_id: int, file: UploadFile = File(...), admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    course = logic.get_course(db, course_id)
    rows = read_rows(await file.read(), CLASS_HEADERS)
    report = {"created": 0, "updated": 0, "skipped": 0, "errors": []}
    try:
        emails = []
        for _, r in rows:
            emails.append(r["email GV"])
        teachers = {}
        for u in clients.users_by_emails(emails):
            teachers[u["email"]] = u
    except ServiceError as exc:
        raise_service_error(exc)

    for line, row in rows:
        code = row["mã lớp"]
        teacher = teachers.get(row["email GV"].lower())
        if not code:
            report["errors"].append({"row": line, "message": "Thiếu mã lớp"})
            continue
        if teacher is None or teacher["role"] != "TEACHER":
            report["errors"].append({"row": line, "message": f"Không tìm thấy GV có email {row['email GV']}"})
            continue
        cls = db.query(ClassRoom).filter(ClassRoom.code == code).first()
        if cls is None:
            db.add(ClassRoom(course_id=course.course_id, code=code, name=row["tên lớp"] or None,
                             semester=row["học kỳ"] or None, teacher_id=teacher["user_id"]))
            report["created"] += 1
        elif cls.course_id != course.course_id:
            report["errors"].append({"row": line, "message": f"Mã lớp {code} đã thuộc môn khác"})
            continue
        elif cls.name == (row["tên lớp"] or None) and cls.semester == (row["học kỳ"] or None) and cls.teacher_id == teacher["user_id"]:
            report["skipped"] += 1
        else:
            cls.name = row["tên lớp"] or cls.name
            cls.semester = row["học kỳ"] or cls.semester
            if cls.status == "ACTIVE":
                cls.teacher_id = teacher["user_id"]
            report["updated"] += 1
        db.commit()
    return report


@router.get("/api/classes/{class_id}/members/import/template/")
def member_template(class_id: int, admin: CurrentUser = Depends(require_admin)):
    return Response(content=make_template(MEMBER_HEADERS), media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="mau_sv_cua_lop.xlsx"'})


@router.post("/api/classes/{class_id}/members/import/")
async def import_members(class_id: int, file: UploadFile = File(...), admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    if cls.status != "ACTIVE":
        fail(400, "CLASS_ENDED", "Lớp đã kết thúc, không import SV được")
    rows = read_rows(await file.read(), MEMBER_HEADERS)
    report = {"created": 0, "updated": 0, "skipped": 0, "errors": []}
    try:
        codes = []
        for _, r in rows:
            codes.append(r["MSSV"])
        found = {}
        for item in logic.lookup_codes(db, cls, codes):
            found[item["student_code"]] = item
    except ServiceError as exc:
        raise_service_error(exc)

    for line, row in rows:
        info = found.get(row["MSSV"])
        if info is None or info["status"] == "not_found":
            report["errors"].append({"row": line, "message": f"MSSV {row['MSSV']} không tồn tại"})
        elif info["status"] == "in_class":
            report["skipped"] += 1
        elif info["status"] == "other_class":
            report["errors"].append({"row": line, "message": f"SV {row['MSSV']} đang học lớp {info['other_class_code']} cùng môn"})
        elif not logic.is_member(db, cls.class_id, info["user_id"]):
            db.add(ClassMember(class_id=cls.class_id, student_id=info["user_id"]))
            db.commit()
            report["created"] += 1
    return report
