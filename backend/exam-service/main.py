from fastapi import FastAPI

from app_setup import setup_app
from routers import exams, internal

app = FastAPI(title="Exam Service")
setup_app(app)

app.include_router(exams.router)
app.include_router(internal.router)
