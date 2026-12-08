from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from db import get_db
from models import User
from schemas import CodesRequest, EmailsRequest
from security import verify_internal_key

router = APIRouter(prefix="/internal/users", tags=["Nội bộ"], dependencies=[Depends(verify_internal_key)])


def brief(user: User) -> dict:
    return {
        "user_id": user.user_id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "student_code": user.student_code,
        "phone": user.phone,
        "is_active": user.is_active,
    }


@router.get("")
def get_users(ids: str = Query(default=""), db: Session = Depends(get_db)):
    id_list = []
    for x in ids.split(","):
        if x.strip().isdigit():
            id_list.append(int(x))
    if not id_list:
        return []
    users = db.query(User).filter(User.user_id.in_(id_list), User.status == "ACTIVE").all()
    result = []
    for u in users:
        result.append(brief(u))
    return result


@router.post("/by-codes")
def by_codes(body: CodesRequest, db: Session = Depends(get_db)):
    codes = []
    for c in body.student_codes:
        if c and c.strip():
            codes.append(c.strip())
    found = {}
    if codes:
        for u in db.query(User).filter(User.student_code.in_(codes), User.status == "ACTIVE").all():
            found[u.student_code] = u
    result = []
    for code in codes:
        user = found.get(code)
        if user is None or user.role != "STUDENT":
            result.append({"student_code": code, "error": "MSSV không tồn tại"})
        else:
            result.append({"student_code": code, "user_id": user.user_id, "full_name": user.full_name, "email": user.email})
    return result


@router.post("/by-emails")
def by_emails(body: EmailsRequest, db: Session = Depends(get_db)):
    emails = []
    for e in body.emails:
        if e and e.strip():
            emails.append(e.strip().lower())
    users = db.query(User).filter(User.email.in_(emails), User.status == "ACTIVE").all() if emails else []
    result = []
    for u in users:
        result.append(brief(u))
    return result
