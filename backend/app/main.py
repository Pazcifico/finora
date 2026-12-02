import json
import logging
from collections.abc import Awaitable, Callable
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import literal, select
from sqlalchemy.exc import OperationalError, TimeoutError
from starlette.exceptions import HTTPException

from app.ai_api import router as intelligence_router
from app.api_v1 import router
from app.config import get_settings
from app.finance_api import router as finance_router
from app.identity_security import DB
from app.planning_alerts import router as planning_alerts_router
from app.planning_api import router as planning_router
from app.report_api import router as report_router
from app.report_import import router as report_import_router

settings = get_settings()
request_logger = logging.getLogger("uvicorn.error")

app = FastAPI(
    title="Finora API",
    description="Smart financial management for small businesses",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Finora-CSRF", "Idempotency-Key"],
    expose_headers=["X-Request-ID"],
)

app.include_router(router)
app.include_router(finance_router)
app.include_router(planning_router)
app.include_router(planning_alerts_router)
app.include_router(report_router)
app.include_router(report_import_router)
app.include_router(intelligence_router)


@app.middleware("http")
async def security_headers(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    started = monotonic()
    request_id = uuid4().hex
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
    finally:
        request_logger.info(
            "%s",
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "route": getattr(request.scope.get("route"), "path", "unmatched"),
                    "status": status,
                    "duration_ms": round((monotonic() - started) * 1000, 2),
                }
            ),
        )
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith(("/api/v1/auth/", "/api/v1/organizations")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, _error: RequestValidationError) -> JSONResponse:
    return JSONResponse({"error": {"code": "invalid_input"}}, status_code=422)


@app.exception_handler(HTTPException)
async def http_error(_request: Request, error: HTTPException) -> JSONResponse:
    code = (
        error.detail
        if isinstance(error.detail, str) and error.detail.isidentifier()
        else (f"http_{error.status_code}")
    )
    return JSONResponse(
        {"error": {"code": code}}, status_code=error.status_code, headers=error.headers
    )


@app.get("/api/v1/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "healthy", "service": "finora-api", "version": "0.1.0"}


@app.exception_handler(OperationalError)
@app.exception_handler(TimeoutError)
async def database_unavailable(
    _request: Request, _error: OperationalError | TimeoutError
) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": "database_unavailable"}},
        status_code=503,
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/v1/ready", tags=["system"])
def ready(db: DB) -> Response:
    db.scalar(select(literal(1)))
    return JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})
