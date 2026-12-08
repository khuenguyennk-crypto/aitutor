from datetime import datetime

from sqlalchemy.orm import Session

import clients
from models import ClassMember, ClassRoom, Course, MemberRequest, MemberRequestItem
from security import CurrentUser, fail


def require_course_active(course: Course):
    if course.status == "DELETING":
        fail(409, "COURSE_DELETING", "Môn đang được xoá, không thao tác được")


def get_course(db: Session, course_id: int) -> Course:
    course = db.get(Course, course_id)
    if course is None:
        fail(404, "COURSE_NOT_FOUND", "Không tìm thấy môn học")
    require_course_active(course)
    return course


def get_class(db: Session, class_id: int) -> ClassRoom:
    cls = db.get(ClassRoom, class_id)
    if cls is None:
        fail(404, "CLASS_NOT_FOUND", "Không tìm thấy lớp")
    require_course_active(db.get(Course, cls.course_id))
    return cls


def check_admin_or_teacher(user: CurrentUser, cls: ClassRoom):
    if user.is_admin or (user.is_teacher and cls.teacher_id == user.id):
        return
    fail(403, "FORBIDDEN", "Bạn không có quyền với lớp này")


def require_active(cls: ClassRoom):
    if cls.status != "ACTIVE":
        fail(400, "CLASS_ENDED", "Lớp đã kết thúc")


def other_active_class(db: Session, student_id: int, course_id: int, exclude_class_id: int):
    return (
        db.query(ClassRoom)
        .join(ClassMember, ClassMember.class_id == ClassRoom.class_id)
        .filter(
            ClassMember.student_id == student_id,
            ClassRoom.course_id == course_id,
            ClassRoom.status == "ACTIVE",
            ClassRoom.class_id != exclude_class_id,
        )
        .first()
    )


def is_member(db: Session, class_id: int, student_id: int) -> bool:
    return db.query(ClassMember).filter_by(class_id=class_id, student_id=student_id).first() is not None


def has_pending(db: Session, class_id: int, student_id: int) -> bool:
    return (
        db.query(MemberRequestItem)
        .join(MemberRequest, MemberRequest.request_id == MemberRequestItem.request_id)
        .filter(MemberRequest.class_id == class_id, MemberRequestItem.student_id == student_id,
                MemberRequestItem.status == "PENDING")
        .first()
        is not None
    )


def decide_items(db: Session, item_ids: list, status: str, reason: str = None) -> int:
    values = {"status": status, "decided_at": datetime.now()}
    if reason is not None:
        values["reject_reason"] = reason
    changed = (
        db.query(MemberRequestItem)
        .filter(MemberRequestItem.item_id.in_(item_ids), MemberRequestItem.status == "PENDING")
        .update(values, synchronize_session=False)
    )
    return changed


def lookup_codes(db: Session, cls: ClassRoom, codes: list) -> list:
    cleaned = []
    for c in codes:
        if c and c.strip():
            cleaned.append(c.strip())
    codes = cleaned
    seen, unique = set(), []
    for c in codes:
        if c not in seen:
            seen.add(c)
            unique.append(c)
    if not unique:
        return []
    result = []
    for row in clients.users_by_codes(unique):
        item = {"student_code": row["student_code"], "status": "ok", "message": "Hợp lệ"}
        if "error" in row:
            item.update(status="not_found", message=row["error"])
        else:
            item.update(user_id=row["user_id"], full_name=row["full_name"], email=row.get("email"))
            other = other_active_class(db, row["user_id"], cls.course_id, cls.class_id)
            if is_member(db, cls.class_id, row["user_id"]):
                item.update(status="in_class", message="Đã ở lớp này")
            elif has_pending(db, cls.class_id, row["user_id"]):
                item.update(status="pending", message="Đang có yêu cầu chờ duyệt cho lớp này")
            elif other is not None:
                item.update(status="other_class", message=f"Đang học lớp {other.code} cùng môn",
                            other_class_id=other.class_id, other_class_code=other.code)
        result.append(item)
    return result


def add_students(db: Session, cls: ClassRoom, students: list, move: bool):
    require_active(cls)
    conflicts = []
    for s in students:
        other = other_active_class(db, s["user_id"], cls.course_id, cls.class_id)
        if other is not None:
            conflicts.append({**s, "other_class_id": other.class_id, "other_class_code": other.code})
    if conflicts and not move:
        fail(409, "STUDENT_IN_OTHER_CLASS", "Có SV đang học lớp khác cùng môn", conflicts=conflicts)

    added = 0
    for s in students:
        other = other_active_class(db, s["user_id"], cls.course_id, cls.class_id)
        if other is not None:
            db.query(ClassMember).filter_by(class_id=other.class_id, student_id=s["user_id"]).delete()
        if not is_member(db, cls.class_id, s["user_id"]):
            db.add(ClassMember(class_id=cls.class_id, student_id=s["user_id"]))
            added += 1
    return added


def remove_student(db: Session, cls: ClassRoom, student_id: int):
    db.query(ClassMember).filter_by(class_id=cls.class_id, student_id=student_id).delete()
    db.flush()
    mark_empty_if_needed(db, cls)


def mark_empty_if_needed(db: Session, cls: ClassRoom):
    if cls.status == "ENDED" and cls.empty_since is None:
        left = db.query(ClassMember).filter_by(class_id=cls.class_id).count()
        if left == 0:
            cls.empty_since = datetime.now()


def delete_class(db: Session, cls: ClassRoom):
    clients.cleanup_class(cls.class_id)
    db.delete(cls)
    db.commit()


def class_to_dict(cls: ClassRoom, course: Course = None, teacher: dict = None, student_count: int = None) -> dict:
    data = {
        "class_id": cls.class_id,
        "course_id": cls.course_id,
        "code": cls.code,
        "name": cls.name,
        "semester": cls.semester,
        "teacher_id": cls.teacher_id,
        "status": cls.status,
        "ended_at": cls.ended_at.isoformat() if cls.ended_at else None,
    }
    if course is not None:
        data["course_code"] = course.code
        data["course_name"] = course.name
    if teacher is not None:
        data["teacher_name"] = teacher.get("full_name")
        data["teacher_email"] = teacher.get("email")
    if student_count is not None:
        data["student_count"] = student_count
    return data
