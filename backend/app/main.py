"""FastAPI entrypoint for Smart Email Assistant."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.api.routes import (
    accounts,
    agent,
    auth,
    dashboard,
    followups,
    health,
    inbox,
    outreach,
    profile,
    replies,
)
from app.core.audit import install_sensitive_log_filters
from app.core.config import get_settings
from app.core.rate_limit import SlidingWindowRateLimiter
from app.database.init_db import init_db
from app.database.session import is_sqlite_lock_error
from app.integrations.ai_provider import AIProviderError
from app.services.scheduler_service import scheduler

logger = logging.getLogger(__name__)


def create_app(db_engine=None) -> FastAPI:
    install_sensitive_log_filters()
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if db_engine is not None:
            init_db(bind_engine=db_engine)
        else:
            init_db()
        await scheduler.start()
        try:
            yield
        finally:
            await scheduler.stop()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Modular full-stack AI email productivity and outreach platform.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.add_middleware(
        SlidingWindowRateLimiter,
        requests_per_minute=settings.rate_limit_requests_per_minute,
    )

    prefix = settings.api_v1_prefix
    application.include_router(health.router, prefix=prefix)
    application.include_router(auth.router, prefix=prefix)
    application.include_router(profile.router, prefix=prefix)
    application.include_router(accounts.router, prefix=prefix)
    application.include_router(outreach.router, prefix=prefix)
    application.include_router(inbox.router, prefix=prefix)
    application.include_router(replies.router, prefix=prefix)
    application.include_router(followups.router, prefix=prefix)
    application.include_router(dashboard.router, prefix=prefix)
    application.include_router(agent.router, prefix=prefix)

    @application.exception_handler(AIProviderError)
    async def ai_provider_error_handler(_request: Request, exc: AIProviderError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_code": exc.code},
        )

    @application.exception_handler(OperationalError)
    async def database_operational_error_handler(_request: Request, exc: OperationalError):
        # Never expose SQL statements or bound parameters in logs or client responses
        logger.error("Unhandled database OperationalError (%s)", type(exc).__name__)
        if is_sqlite_lock_error(exc):
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "The database is temporarily busy processing another operation. Please retry in a moment.",
                    "error_code": "database_busy",
                },
            )
        return JSONResponse(
            status_code=500,
            content={"detail": "A database error occurred. Please retry.", "error_code": "database_error"},
        )

    @application.get("/", tags=["Root"])
    def root():
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "health": f"{prefix}/health",
            "docs": "/docs",
        }

    return application


app = create_app()
