from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

import clients
import logic
from db import get_db
from http_client import ServiceError, raise_service_error
from models import ClassRoom, Course, MemberRequest, MemberRequestItem
from schemas import ApproveIn, CodesIn, RejectIn
from security import CurrentUser, fail, get_current_user, require_admin

router = APIRouter(tags=["Yêu cầu thêm SV"])


@router.post("/api/classes/{class_id}/member-requests", status_code=201)
def create_request(class_id: int, body: CodesIn, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    if not (user.is_teacher and cls.teacher_id == user.id):
        fail(403, "FORBIDDEN", "Chỉ GV hiện tại của lớp được gửi yêu cầu")
    logic.require_active(cls)
    try:
        rows = logic.lookup_codes(db, cls, body.student_codes)
    except ServiceError as exc:
        raise_service_error(exc)
    valid = []
    for r in rows:
        if r["status"] in ("ok", "other_class"):
            valid.append(r)
    if not valid:
        fail(400, "NOTHING_TO_SEND", "Không có SV hợp lệ để gửi")

    req = MemberRequest(class_id=class_id, requested_by_name=user.name)
    db.add(req)
    db.flush()
    for r in valid:
        db.add(MemberRequestItem(request_id=req.request_id, student_id=r["user_id"]))
    db.commit()
    return {"request_id": req.request_id, "count": len(valid)}


@router.get("/api/classes/{class_id}/member-requests")
def class_requests(class_id: int, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    cls = logic.get_class(db, class_id)
    logic.check_admin_or_teacher(user, cls)
    requests = db.query(MemberRequest).filter_by(class_id=class_id).order_by(MemberRequest.request_id.desc()).all()
    request_ids = []
    for r in requests:
        request_ids.append(r.request_id)
    items = db.query(MemberRequestItem).filter(MemberRequestItem.request_id.in_(request_ids)).all() if requests else []
    student_ids = []
    for i in items:
        student_ids.append(i.student_id)
    try:
        users = clients.users_by_ids(student_ids)
    except ServiceError:
        users = {}
    result = []
    for req in requests:
        rows = []
        for i in items:
            if i.request_id != req.request_id:
                continue
            u = users.get(i.student_id, {})
            rows.append({"item_id": i.item_id, "student_code": u.get("student_code"), "full_name": u.get("full_name"),
                         "status": i.status, "reject_reason": i.reject_reason})
        result.append({"request_id": req.request_id, "requested_by_name": req.requested_by_name,
                       "created_at": req.created_at.isoformat() if req.created_at else None, "items": rows})
    return result


@router.get("/api/member-requests/")
def list_items(
    course: int = Query(default=None),
    class_id: int = Query(default=None, alias="class"),
    status: str = Query(default="PENDING"),
    admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = (
        db.query(MemberRequestItem, MemberRequest, ClassRoom, Course)
        .join(MemberRequest, MemberRequest.request_id == MemberRequestItem.request_id)
        .join(ClassRoom, ClassRoom.class_id == MemberRequest.class_id)
        .join(Course, Course.course_id == ClassRoom.course_id)
    )
    if status:
        q = q.filter(MemberRequestItem.status == status)
    if course:
        q = q.filter(ClassRoom.course_id == course)
    if class_id:
        q = q.filter(ClassRoom.class_id == class_id)
    rows = q.order_by(MemberRequestItem.item_id).all()
    try:
        student_ids = []
        for item, _, _, _ in rows:
            student_ids.append(item.student_id)
        users = clients.users_by_ids(student_ids)
    except ServiceError:
        users = {}
    result = []
    for item, req, cls, crs in rows:
        u = users.get(item.student_id, {})
        result.append({
            "item_id": item.item_id,
            "class_id": cls.class_id, "class_code": cls.code, "class_status": cls.status,
            "course_id": crs.course_id, "course_code": crs.code, "course_name": crs.name,
            "requested_by_name": req.requested_by_name,
            "created_at": req.created_at.isoformat() if req.created_at else None,
            "student_id": item.student_id, "student_code": u.get("student_code"), "full_name": u.get("full_name"),
            "status": item.status, "reject_reason": item.reject_reason,
        })
    return result


@router.get("/api/member-requests/pending-count")
def pending_count(admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    return {"count": db.query(MemberRequestItem).filter_by(status="PENDING").count()}


@router.post("/api/member-requests/approve")
def approve(body: ApproveIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    items = db.query(MemberRequestItem).filter(MemberRequestItem.item_id.in_(body.item_ids), MemberRequestItem.status == "PENDING").all()
    if not items:
        fail(400, "NOTHING_TO_APPROVE", "Không có dòng nào đang chờ duyệt")

    by_class = {}
    for item in items:
        req = db.get(MemberRequest, item.request_id)
        by_class.setdefault(req.class_id, []).append(item)

    try:
        student_ids = []
        for i in items:
            student_ids.append(i.student_id)
        users = clients.users_by_ids(student_ids)
    except ServiceError as exc:
        raise_service_error(exc)

    missing = []
    for item in items:
        if item.student_id not in users:
            missing.append(item.item_id)
    if missing:
        fail(409, "STUDENT_NOT_FOUND", "Có SV không còn trong hệ thống, hãy từ chối các dòng đó", item_ids=missing)

    conflicts = []
    for class_id, class_items in by_class.items():
        cls = logic.get_class(db, class_id)
        if cls.status != "ACTIVE":
            fail(400, "CLASS_ENDED", f"Lớp {cls.code} đã kết thúc, không duyệt được")
        for item in class_items:
            other = logic.other_active_class(db, item.student_id, cls.course_id, cls.class_id)
            if other is not None:
                u = users.get(item.student_id, {})
                conflicts.append({"item_id": item.item_id, "student_code": u.get("student_code"), "full_name": u.get("full_name"),
                                  "other_class_code": other.code, "class_code": cls.code})
    if conflicts and not body.move:
        fail(409, "STUDENT_IN_OTHER_CLASS", "Có SV đang học lớp khác cùng môn", conflicts=conflicts)

    item_ids = []
    for item in items:
        item_ids.append(item.item_id)
    changed = logic.decide_items(db, item_ids, "APPROVED")
    if changed != len(item_ids):
        db.rollback()
        fail(409, "ALREADY_DECIDED", "Có yêu cầu vừa được Admin khác xử lý, vui lòng tải lại trang")

    for class_id, class_items in by_class.items():
        cls = logic.get_class(db, class_id)
        students = []
        for i in class_items:
            students.append({"user_id": i.student_id})
        logic.add_students(db, cls, students, move=True)
    db.commit()
    return {"approved": len(items)}


@router.post("/api/member-requests/reject")
def reject(body: RejectIn, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    reason = body.reason.strip()
    if not reason:
        fail(400, "REASON_REQUIRED", "Phải ghi lý do từ chối")
    item_ids = []
    for item_id in body.item_ids:
        if item_id not in item_ids:
            item_ids.append(item_id)
    if not item_ids:
        fail(400, "NOTHING_TO_REJECT", "Không có dòng nào để từ chối")
    changed = logic.decide_items(db, item_ids, "REJECTED", reason)
    if changed != len(item_ids):
        db.rollback()
        fail(409, "ALREADY_DECIDED", "Có yêu cầu vừa được Admin khác xử lý, vui lòng tải lại trang")
    db.commit()
    return {"rejected": changed}
