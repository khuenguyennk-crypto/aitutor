import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

import saga
from app_setup import setup_app
from db import SessionLocal
from models import User
from routers import auth, internal, users

logger = logging.getLogger("auth")
logging.basicConfig(level=logging.INFO)

SAGA_SECONDS = 15


def seed_admin():
    email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()
    if not email:
        return
    db = SessionLocal()
    try:
        if db.query(User).filter(User.email == email).first() is None:
            db.add(User(email=email, full_name=os.getenv("ADMIN_NAME", "Quản trị viên"), role="ADMIN"))
            db.commit()
    finally:
        db.close()


async def saga_loop():
    while True:
        await asyncio.sleep(SAGA_SECONDS)
        try:
            count = await asyncio.to_thread(saga.retry_stuck_users)
            if count > 0:
                logger.info("Đã thử xoá lại %s tài khoản đang kẹt", count)
        except Exception:
            logger.exception("Việc nền xoá tài khoản bị lỗi")


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_admin()
    saga_task = asyncio.create_task(saga_loop())
    yield
    saga_task.cancel()


app = FastAPI(title="Auth Service", lifespan=lifespan)
setup_app(app)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(internal.router)
