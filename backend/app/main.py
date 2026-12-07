"""FastAPI Modular Monolith Entrypoint (Phase 1)."""

import asyncio
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from contextlib import asynccontextmanager
from typing import Any, Literal, cast
from uuid import uuid4

import structlog
from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import get_settings
from app.core.database import get_engine, verify_database_connectivity
from app.core.exceptions import (
    AppError,
    app_error_handler,
    build_error_payload,
    http_exception_handler,
    validation_exception_handler,
)
from app.core.logging import configure_logging, get_logger
from app.core.rate_limit import rate_limiter
from app.core.telemetry import telemetry_registry
from app.modules.admin.router import router as admin_router
from app.modules.assistant.router import router as assistant_router
from app.modules.claims.router import router as claims_router
from app.modules.customers.router import router as customers_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.documents.router import router as documents_router
from app.modules.fraud.router import router as fraud_router
from app.modules.health.router import router as health_router
from app.modules.identity.router import router as identity_router
from app.modules.intelligence.router import router as intelligence_router
from app.modules.life.router import router as life_router
from app.modules.location.router import router as location_router
from app.modules.location.service import close_shared_location_http_client
from app.modules.motor.assessments.router import router as motor_assessments_router
from app.modules.motor.decisions.router import router as motor_decisions_router
from app.modules.motor.ml.router import router as motor_ml_router
from app.modules.payments.finance_router import router as finance_router
from app.modules.payments.router import router as payments_router
from app.modules.phase9.router import router as phase9_router
from app.modules.phase9.system_router import router as system_notifications_router
from app.modules.policies.router import router as policies_router
from app.modules.policy_links.router import router as policy_links_router
from app.modules.services.router import router as services_router
from app.modules.staff.router import router as staff_router
from app.modules.vehicles.router import router as vehicles_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    get_logger(__name__).info(
        "app_startup",
        app_env=settings.app_env,
        insuremate_provider=settings.insuremate_provider,
        payment_gateway_mode=settings.payment_gateway_mode,
        avatar_storage_backend=settings.avatar_storage_backend,
        document_storage_backend=settings.document_storage_backend,
    )
    yield
    await close_shared_location_http_client()
    try:
        await get_engine().dispose()
    except RuntimeError:
        pass


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/api/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "Accept-Language"],
    )

    @app.middleware("http")
    async def request_context_and_cache_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex[:16]}"
        trace_id = request.headers.get("X-Trace-ID") or f"tr_{uuid4().hex[:16]}"
        request.state.request_id = request_id
        request.state.trace_id = trace_id
        started = time.perf_counter()
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            trace_id=trace_id,
            service="autoinsure-api",
            environment=settings.app_env,
            path=request.url.path,
        )
        try:
            response: Response = await call_next(request)
            duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
            telemetry_registry.record_http_request(
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=duration_ms,
            )
            if response.status_code >= 500:
                get_logger(__name__).error(
                    "http_request_failed",
                    method=request.method,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
            elif response.status_code in {401, 403, 429}:
                get_logger(__name__).warning(
                    "http_security_response",
                    method=request.method,
                    status_code=response.status_code,
                    duration_ms=duration_ms,
                )
        finally:
            structlog.contextvars.clear_contextvars()
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Trace-ID"] = trace_id
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store, private"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
            response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(self)"
            if settings.app_env == "production":
                response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", "unknown")
        get_logger(__name__).error(
            "unhandled_server_exception",
            request_id=request_id,
            path=request.url.path,
            err_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=build_error_payload("INTERNAL_ERROR", "An unexpected error occurred.", request_id),
        )

    app.add_exception_handler(AppError, cast(Any, app_error_handler))
    app.add_exception_handler(HTTPException, cast(Any, http_exception_handler))
    app.add_exception_handler(RequestValidationError, cast(Any, validation_exception_handler))
    app.add_exception_handler(Exception, unhandled_exception_handler)

    @app.get("/api/v1/health/live", tags=["Health"])
    async def health_live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/v1/health/ready", tags=["Health"])
    async def health_ready() -> Response:
        try:
            payload = await verify_database_connectivity()
            return JSONResponse(status_code=status.HTTP_200_OK, content=payload)
        except Exception:
            telemetry_registry.record_dependency_failure("database")
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "unhealthy", "database": "unavailable"},
            )

    @app.get("/api/v1/health/deps", tags=["Health"])
    async def health_dependencies() -> Response:
        """Safe dependency health check without exposing secrets or connection strings."""
        db_ok = False
        try:
            await verify_database_connectivity()
            db_ok = True
        except Exception:
            telemetry_registry.record_dependency_failure("database")
            db_ok = False

        body = {
            "status": "healthy" if db_ok else "degraded",
            "environment": settings.app_env,
            "dependencies": {
                "database": "connected" if db_ok else "unavailable",
                "auth": "configured" if settings.supabase_url != "https://example.supabase.co" else "not_configured",
                "storage": settings.document_storage_backend,
                "payment_gateway": settings.payment_gateway_mode,
                "ai_provider": settings.insuremate_provider,
                "email_provider": settings.email_provider_mode,
            },
        }
        return JSONResponse(
            status_code=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=body,
        )

    class ClientTelemetryEventRequest(BaseModel):
        model_config = ConfigDict(extra="forbid")

        event_type: Literal["js_error", "api_failure", "route_load_error", "navigation_timing"]
        route: str = Field(min_length=1, max_length=160)
        error_code: str | None = Field(default=None, max_length=64)
        duration_ms: float | None = Field(default=None, ge=0, le=300_000)
        message: str = Field(default="", max_length=240)

    @app.post("/api/v1/telemetry/client-events", status_code=status.HTTP_202_ACCEPTED, tags=["Telemetry"])
    async def ingest_client_telemetry_event(
        request: Request,
        payload: ClientTelemetryEventRequest,
    ) -> dict[str, str]:
        client_ip = request.client.host if request.client else "unknown"
        rate_limiter.check_and_consume(f"client-telemetry:{client_ip}", limit=60, window_seconds=60)
        if payload.event_type in {"js_error", "route_load_error", "api_failure"}:
            telemetry_registry.record_frontend_error()
            get_logger(__name__).warning(
                "frontend_telemetry_event",
                event_type=payload.event_type,
                route=payload.route.split("?")[0],
                error_code=payload.error_code,
                duration_ms=payload.duration_ms,
            )
        return {"status": "accepted"}

    app.include_router(identity_router, prefix="/api/v1")
    app.include_router(customers_router, prefix="/api/v1")
    app.include_router(dashboard_router, prefix="/api/v1")
    app.include_router(vehicles_router, prefix="/api/v1")
    app.include_router(policies_router, prefix="/api/v1")
    app.include_router(claims_router, prefix="/api/v1")
    app.include_router(documents_router, prefix="/api/v1")
    app.include_router(intelligence_router, prefix="/api/v1")
    app.include_router(payments_router, prefix="/api/v1")
    app.include_router(finance_router, prefix="/api/v1")
    app.include_router(policy_links_router, prefix="/api/v1")
    app.include_router(services_router, prefix="/api/v1")
    app.include_router(assistant_router, prefix="/api/v1")
    app.include_router(phase9_router, prefix="/api/v1")
    app.include_router(system_notifications_router, prefix="/api/v1")
    app.include_router(location_router, prefix="/api/v1")
    app.include_router(staff_router, prefix="/api/v1")
    app.include_router(admin_router, prefix="/api/v1")
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(life_router, prefix="/api/v1")
    app.include_router(motor_ml_router, prefix="/api/v1")
    app.include_router(motor_assessments_router, prefix="/api/v1")
    app.include_router(motor_decisions_router, prefix="/api/v1")
    app.include_router(fraud_router, prefix="/api/v1")
    return app


app = create_app()
