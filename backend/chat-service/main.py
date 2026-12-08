import logging

from fastapi import FastAPI

from app_setup import setup_app
from routers import conversations, internal, stream

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Chat Service")
setup_app(app)

app.include_router(conversations.router)
app.include_router(stream.router)
app.include_router(internal.router)
