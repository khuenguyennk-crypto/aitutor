import re

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

import clients
import saga
from db import get_db
from excel import make_template, read_rows
from http_client import ServiceError
from models import User
from schemas import UserCreate, UserOut, UserUpdate
from security import CurrentUser, fail, require_admin

router = APIRouter(prefix="/api/users", tags=["Người dùng"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ROLES = ("STUDENT", "TEACHER", "ADMIN")

TEMPLATE_HEADERS = {
    "TEACHER": ["email", "họ tên", "SĐT"],
    "STUDENT": ["MSSV", "họ tên", "email"],
}


def normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not EMAIL_RE.match(email):
        fail(400, "INVALID_EMAIL", "Email sai định dạng")
    return email


def check_unique(db: Session, email: str, student_code, exclude_id=None):
    q = db.query(User).filter(User.email == email)
    if exclude_id:
        q = q.filter(User.user_id != exclude_id)
    if q.first():
        fail(409, "EMAIL_EXISTS", "Email đã có trong hệ thống")
    if student_code:
        q = db.query(User).filter(User.student_code == student_code)
        if exclude_id:
            q = q.filter(User.user_id != exclude_id)
        if q.first():
            fail(409, "STUDENT_CODE_EXISTS", "MSSV đã có trong hệ thống")


@router.get("/", response_model=list[UserOut])
def list_users(
    role: str = Query(default=None),
    search: str = Query(default=None),
    admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(User.full_name.ilike(like), User.email.ilike(like), User.student_code.ilike(like)))
    return q.order_by(User.user_id.desc()).all()


@router.post("/", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    if body.role not in ROLES:
        fail(400, "INVALID_ROLE", "Vai trò không hợp lệ")
    email = normalize_email(body.email)
    code = (body.student_code or "").strip() or None
    if body.role == "STUDENT" and not code:
        fail(400, "STUDENT_CODE_REQUIRED", "SV phải có MSSV")
    if body.role != "STUDENT":
        code = None
    check_unique(db, email, code)
    phone = None
    if body.role != "STUDENT":
        phone = (body.phone or "").strip() or None
    user = User(email=email, full_name=body.full_name.strip(), role=body.role, student_code=code, phone=phone)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/import/template/")
def import_template(role: str, admin: CurrentUser = Depends(require_admin)):
    if role not in TEMPLATE_HEADERS:
        fail(400, "INVALID_ROLE", "Chỉ có file mẫu cho GV và SV")
    data = make_template(TEMPLATE_HEADERS[role])
    name = "mau_giao_vien.xlsx" if role == "TEACHER" else "mau_sinh_vien.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post("/import/")
async def import_users(
    role: str,
    file: UploadFile = File(...),
    admin: CurrentUser = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if role not in TEMPLATE_HEADERS:
        fail(400, "INVALID_ROLE", "Chỉ import được GV hoặc SV")
    headers = TEMPLATE_HEADERS[role]
    rows = read_rows(await file.read(), headers)
    report = {"created": 0, "updated": 0, "skipped": 0, "errors": []}

    for line, row in rows:
        try:
            email = normalize_email(row["email"])
        except Exception:
            report["errors"].append({"row": line, "message": "Email sai định dạng"})
            continue
        name = row["họ tên"]
        code = row.get("MSSV") or None
        phone = row.get("SĐT") or None
        if role == "STUDENT" and not code:
            report["errors"].append({"row": line, "message": "SV thiếu MSSV"})
            continue

        user = db.query(User).filter(User.email == email).first()
        if code:
            other = db.query(User).filter(User.student_code == code).first()
            if other and (user is None or other.user_id != user.user_id):
                report["errors"].append({"row": line, "message": f"MSSV {code} đã thuộc người khác"})
                continue
        if user is not None and user.status == "DELETING":
            report["errors"].append({"row": line, "message": "Tài khoản này đang được xoá"})
            continue
        if user is not None and user.role != role:
            report["errors"].append({"row": line, "message": "Email đã thuộc tài khoản có vai trò khác"})
            continue

        if user is None:
            db.add(User(email=email, full_name=name, role=role, student_code=code, phone=phone))
            report["created"] += 1
        elif user.full_name == name and user.student_code == code and (role == "STUDENT" or user.phone == phone):
            report["skipped"] += 1
        else:
            user.full_name = name or user.full_name
            if role == "STUDENT":
                user.student_code = code
            else:
                user.phone = phone
            report["updated"] += 1
        db.commit()
    return report


@router.get("/{user_id}/", response_model=UserOut)
def get_user(user_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        fail(404, "USER_NOT_FOUND", "Không tìm thấy người dùng")
    return user


@router.patch("/{user_id}/", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        fail(404, "USER_NOT_FOUND", "Không tìm thấy người dùng")
    if user.status == "DELETING":
        fail(409, "ACCOUNT_DELETING", "Tài khoản đang được xoá, không sửa được")
    if body.is_active is False and user_id == admin.id:
        fail(400, "CANNOT_LOCK_SELF", "Không tự khoá được chính mình")

    email = normalize_email(body.email) if body.email is not None else user.email
    code = user.student_code
    if body.student_code is not None and user.role == "STUDENT":
        code = body.student_code.strip()
        if not code:
            fail(400, "STUDENT_CODE_REQUIRED", "SV phải có MSSV")
    check_unique(db, email, code, exclude_id=user_id)

    user.email = email
    user.student_code = code
    if body.full_name is not None:
        user.full_name = body.full_name.strip()
    if body.phone is not None and user.role != "STUDENT":
        user.phone = body.phone.strip() or None
    if body.is_active is not None:
        user.is_active = body.is_active
    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}/", status_code=204)
def delete_user(user_id: int, admin: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    if user_id == admin.id:
        fail(400, "CANNOT_DELETE_SELF", "Không xoá được chính mình")
    user = db.get(User, user_id)
    if user is None:
        fail(404, "USER_NOT_FOUND", "Không tìm thấy người dùng")

    if user.status == "ACTIVE":
        if user.role == "TEACHER":
            try:
                has_classes = clients.teacher_has_active_classes(user_id)
            except ServiceError:
                fail(503, "SERVICE_UNAVAILABLE", "Chưa kiểm tra được lớp của GV. Thử lại sau.")
            if has_classes:
                fail(409, "TEACHER_HAS_CLASSES",
                     "GV còn lớp đang dạy. Hãy chuyển lớp cho GV khác hoặc kết thúc lớp trước.")
        saga.mark_user_deleting(db, user_id)

    if saga.run_delete_user(db, user_id) == "DELETED":
        return Response(status_code=204)
    return JSONResponse(
        status_code=202,
        content={"user_id": user_id, "status": "DELETING",
                 "message": "Tài khoản đang được xoá. Một số dịch vụ chưa phản hồi, hệ thống sẽ tự hoàn tất."},
    )
