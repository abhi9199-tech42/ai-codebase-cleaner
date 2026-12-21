"""Top-level API router assembling all v1 route modules."""

from fastapi import APIRouter, Depends, Request

from app.api.v1 import (
    approvals,
    analysis,
    detection,
    delivery,
    graph,
    history,
    patches,
    projects,
    scoring,
    sandbox,
    validation,
)
from app.api.deps import get_api_key
from app.core.config import settings

api_router = APIRouter()

API_PREFIX = "/api/v1"

_TYPE_HINTS = {
    "GET": "read",
    "POST": "create / run",
    "PUT": "replace",
    "PATCH": "update",
    "DELETE": "delete",
}


@api_router.get("", tags=["system"], summary="API index")
def api_index(request: Request):
    """Discovery endpoint so `GET /api/v1` returns something useful instead of 404.

    Lists every registered v1 route (method + path) straight from the live app,
    so the index can never drift away from the actual router table.
    """
    endpoints: list[dict[str, str]] = []

    # OpenAPI paths are the single source of truth for what's registered.
    try:
        openapi = request.app.openapi()
    except Exception:  # pragma: no cover - defensive
        openapi = {"paths": {}}

    for path, methods in openapi.get("paths", {}).items():
        if not path.startswith(API_PREFIX):
            continue
        for method in sorted(methods.keys()):
            if method in {"parameters"}:
                continue
            endpoints.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "purpose": _TYPE_HINTS.get(method.upper(), "call"),
                }
            )

    endpoints.sort(key=lambda e: (e["path"], e["method"]))
    endpoints.sort(key=lambda e: (e["path"], e["method"]))

    return {
        "service": "AI Codebase Cleaner API",
        "version": "v1",
        "docs": "/docs",
        "openapi": "/openapi.json",
        "health": "/health",
        "groups": [
            "projects",
            "analysis",
            "graph",
            "scoring",
            "detection",
            "sandbox",
            "validation",
            "patches",
            "approvals",
            "delivery",
            "history",
        ],
        "endpoint_count": len(endpoints),
        "endpoints": endpoints,
    }


@api_router.get("/health", tags=["system"], summary="API health check")
def api_health():
    """Health check endpoint under the /api/v1 prefix.

    The frontend's connectivity check calls GET /api/v1/health, so this route
    mirrors the root-level /health for consistency.
    """
    return {
        "status": "ok",
        "service": "AI Codebase Cleaner API",
        "version": settings.APP_VERSION,
        "api_version": "v1",
        "environment": settings.ENVIRONMENT,
    }

api_router.include_router(projects.router, prefix="/projects", tags=["projects"], dependencies=[Depends(get_api_key)])
api_router.include_router(analysis.router, prefix="/analysis", tags=["analysis"], dependencies=[Depends(get_api_key)])
api_router.include_router(graph.router, prefix="/graph", tags=["graph"], dependencies=[Depends(get_api_key)])
api_router.include_router(scoring.router, prefix="/scoring", tags=["scoring"], dependencies=[Depends(get_api_key)])
api_router.include_router(detection.router, prefix="/detection", tags=["detection"], dependencies=[Depends(get_api_key)])
api_router.include_router(sandbox.router, prefix="/sandbox", tags=["sandbox"], dependencies=[Depends(get_api_key)])
api_router.include_router(validation.router, prefix="/validation", tags=["validation"], dependencies=[Depends(get_api_key)])
api_router.include_router(patches.router, prefix="/patches", tags=["patches"], dependencies=[Depends(get_api_key)])
api_router.include_router(approvals.router, prefix="/approvals", tags=["approvals"], dependencies=[Depends(get_api_key)])
api_router.include_router(delivery.router, prefix="/delivery", tags=["delivery"], dependencies=[Depends(get_api_key)])
api_router.include_router(history.router, prefix="/history", tags=["history"], dependencies=[Depends(get_api_key)])
