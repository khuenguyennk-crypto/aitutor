import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI

import logic
import saga
from app_setup import setup_app
from db import SessionLocal
from http_client import ServiceError
from models import ClassRoom
from routers import classes, courses, internal, requests

logger = logging.getLogger("course")
logging.basicConfig(level=logging.INFO)

DAY_SECONDS = 24 * 60 * 60
SAGA_SECONDS = 15


def auto_delete_empty_classes():
    db = SessionLocal()
    try:
        limit = datetime.now() - timedelta(days=30)
        old = db.query(ClassRoom).filter(ClassRoom.status == "ENDED", ClassRoom.empty_since.isnot(None),
                                         ClassRoom.empty_since <= limit).all()
        for cls in old:
            try:
                logic.delete_class(db, cls)
                logger.info("Đã tự xoá lớp %s", cls.code)
            except ServiceError:
                db.rollback()
                logger.warning("Chưa xoá được lớp %s, hôm sau thử lại", cls.code)
    finally:
        db.close()


async def daily_loop():
    await asyncio.sleep(60)
    while True:
        try:
            await asyncio.to_thread(auto_delete_empty_classes)
        except Exception:
            logger.exception("Việc nền tự xoá lớp bị lỗi")
        await asyncio.sleep(DAY_SECONDS)


async def saga_loop():
    while True:
        await asyncio.sleep(SAGA_SECONDS)
        try:
            count = await asyncio.to_thread(saga.retry_stuck_courses)
            if count > 0:
                logger.info("Đã thử xoá lại %s môn đang kẹt", count)
        except Exception:
            logger.exception("Việc nền xoá môn bị lỗi")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(daily_loop())
    saga_task = asyncio.create_task(saga_loop())
    yield
    saga_task.cancel()
    task.cancel()


app = FastAPI(title="Course Service", lifespan=lifespan)
setup_app(app)

app.include_router(courses.router)
app.include_router(classes.router)
app.include_router(requests.router)
app.include_router(internal.router)
