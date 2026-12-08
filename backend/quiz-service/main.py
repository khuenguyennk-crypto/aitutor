import logging

from fastapi import FastAPI

from app_setup import setup_app
from routers import attempts, internal, quizzes

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Quiz Service")
setup_app(app)

app.include_router(quizzes.router)
app.include_router(attempts.router)
app.include_router(internal.router)
