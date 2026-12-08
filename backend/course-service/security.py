import os
from dataclasses import dataclass
from urllib.parse import unquote

from fastapi import Depends, Header, HTTPException

INTERNAL_KEY = os.getenv("INTERNAL_KEY", "dev-internal-key")


def fail(status: int, code: str, message: str, **extra):
    detail = {"code": code, "message": message}
    detail.update(extra)
    raise HTTPException(status_code=status, detail=detail)


@dataclass
class CurrentUser:
    id: int
    role: str
    name: str

    @property
    def is_admin(self) -> bool:
        return self.role == "ADMIN"

    @property
    def is_teacher(self) -> bool:
        return self.role == "TEACHER"

    @property
    def is_student(self) -> bool:
        return self.role == "STUDENT"


def get_current_user(
    x_internal_key: str = Header(default=None),
    x_user_id: str = Header(default=None),
    x_user_role: str = Header(default=None),
    x_user_name: str = Header(default=None),
) -> CurrentUser:
    if x_internal_key != INTERNAL_KEY or not x_user_id:
        fail(401, "UNAUTHORIZED", "Chưa đăng nhập")
    return CurrentUser(id=int(x_user_id), role=x_user_role or "", name=unquote(x_user_name or ""))


def require_admin(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    if not user.is_admin:
        fail(403, "FORBIDDEN", "Chỉ Admin được làm việc này")
    return user


def verify_internal_key(x_internal_key: str = Header(default=None)) -> None:
    if x_internal_key != INTERNAL_KEY:
        fail(401, "INVALID_INTERNAL_KEY", "Khóa nội bộ không hợp lệ")
