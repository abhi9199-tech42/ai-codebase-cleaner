"""FastAPI application entry point.

AI Codebase Cleaner & Intelligent Architecture Optimizer — Backend.

Architecture per PRD Section 19 / BUILD_PLAN Section 4:
  - Python + FastAPI
  - PostgreSQL (metadata, change history, scores) / SQLite for local dev
  - Redis (caching + Celery job queue)
  - Code intelligence: Python AST + Tree-sitter
  - Phased build: Phase 1 (Code Understanding) implemented here; Phases 2–5
    are provided as typed service interfaces ready to be implemented.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import is_rejected_api_key, settings
from app.db.session import engine, init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fail closed at startup if the required API key was not configured.
    if not settings.API_KEY or not settings.API_KEY.strip():
        raise RuntimeError("API_KEY must be set before starting the API")
    if is_rejected_api_key(settings.API_KEY):
        raise RuntimeError(
            "API_KEY uses a previously leaked value; generate a new key"
        )
    # Create tables on startup in dev. Run `alembic upgrade head` in production.
    init_db()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered code intelligence and controlled refactoring platform. "
        "Understands an entire Python project, proposes safe improvements, "
        "validates them in isolation, and delivers via Git branch / pull request."
    ),
    contact={"name": "AI Codebase Cleaner"},
    license_info={"name": "Proprietary"},
    lifespan=lifespan,
)

# CORS for the Next.js frontend (localhost:3000 in dev).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/", tags=["system"])
def root():
    return {
        "message": "AI Codebase Cleaner Backend",
        "api": "/api/v1",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "health": "/health",
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    # Browsers request this automatically; answer quietly instead of logging a 404.
    return Response(status_code=204)
