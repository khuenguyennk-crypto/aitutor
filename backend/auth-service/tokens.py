import os
import time

import jwt

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
ACCESS_SECONDS = 60 * 60
REFRESH_SECONDS = 7 * 24 * 60 * 60


def create_access(user) -> str:
    payload = {
        "sub": str(user.user_id),
        "role": user.role,
        "name": user.full_name or user.email,
        "type": "access",
        "exp": int(time.time()) + ACCESS_SECONDS,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def create_refresh(user) -> str:
    payload = {"sub": str(user.user_id), "type": "refresh", "exp": int(time.time()) + REFRESH_SECONDS}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def read_refresh(token: str):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if payload.get("type") != "refresh":
        return None
    return int(payload["sub"])
