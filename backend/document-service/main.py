from fastapi import FastAPI

from app_setup import setup_app
from routers import documents, internal

app = FastAPI(title="Document Service")
setup_app(app)

app.include_router(documents.router)
app.include_router(internal.router)
