import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import settings

app = FastAPI(title=settings.PROJECT_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)

# Serve locally-stored receipts when Bunny isn't configured.
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.UPLOAD_DIR), name="uploads")


@app.on_event("startup")
def _startup() -> None:
    # Ensure the Postgres schema exists when using the DB backend.
    if settings.DATABASE_URL:
        from app.core.db import init_db

        init_db()


@app.get("/health")
def health() -> dict:
    backend = "postgres" if settings.DATABASE_URL else "json"
    return {"status": "ok", "service": settings.PROJECT_NAME, "storage": backend}
