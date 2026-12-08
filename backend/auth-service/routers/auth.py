import os

from fastapi import APIRouter, Depends
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy.orm import Session

import tokens
from db import get_db
from models import User
from schemas import GoogleLoginRequest, RefreshRequest, UserOut
from security import CurrentUser, fail, get_current_user

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")

router = APIRouter(prefix="/api/auth", tags=["Đăng nhập"])


@router.post("/google/")
def login_google(body: GoogleLoginRequest, db: Session = Depends(get_db)):
    try:
        info = google_id_token.verify_oauth2_token(body.id_token, google_requests.Request(), GOOGLE_CLIENT_ID)
    except ValueError:
        fail(401, "INVALID_GOOGLE_TOKEN", "Mã đăng nhập Google không hợp lệ")
    if not info.get("email_verified"):
        fail(401, "EMAIL_NOT_VERIFIED", "Email Google chưa được xác minh")

    email = info["email"].strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        fail(403, "EMAIL_NOT_FOUND", "Email này chưa có trong hệ thống. Vui lòng liên hệ Admin để được thêm vào.")
    if not user.is_active:
        fail(403, "ACCOUNT_LOCKED", "Tài khoản đã bị khóa.")
    if user.status == "DELETING":
        fail(403, "ACCOUNT_DELETING", "Tài khoản đang được xoá.")

    if user.google_id is None:
        user.google_id = info["sub"]
    elif user.google_id != info["sub"]:
        fail(403, "GOOGLE_ACCOUNT_MISMATCH", "Tài khoản Google không khớp với tài khoản đã gắn")
    user.avatar_url = info.get("picture")
    if not user.full_name:
        user.full_name = info.get("name")
    db.commit()
    db.refresh(user)

    return {
        "access": tokens.create_access(user),
        "refresh": tokens.create_refresh(user),
        "user": UserOut.model_validate(user).model_dump(),
    }


@router.post("/token/refresh/")
def refresh_token(body: RefreshRequest, db: Session = Depends(get_db)):
    user_id = tokens.read_refresh(body.refresh)
    if user_id is None:
        fail(401, "INVALID_TOKEN", "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại")
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.status == "DELETING":
        fail(401, "INVALID_TOKEN", "Tài khoản không còn dùng được")
    return {"access": tokens.create_access(user)}


@router.get("/me/", response_model=UserOut)
def me(current: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    user = db.get(User, current.id)
    if user is None:
        fail(404, "USER_NOT_FOUND", "Không tìm thấy người dùng")
    return user
