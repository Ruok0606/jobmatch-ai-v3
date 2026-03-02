"""FastAPI application — app factory with modular route registration."""

import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import create_tables

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # ── CORS ────────────────────────────────────────
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Auth middleware ──────────────────────────────
    @application.middleware("http")
    async def auth_middleware(request: Request, call_next):
        if not settings.api_auth_key:
            return await call_next(request)
        path = request.url.path
        if path in ("/", "/api/health", "/docs", "/redoc", "/openapi.json") or path.startswith("/static"):
            return await call_next(request)
        if path.startswith("/api/"):
            auth = request.headers.get("authorization", "")
            if not auth.startswith("Bearer ") or auth[7:] != settings.api_auth_key:
                return JSONResponse(status_code=401, content={"detail": "Invalid or missing API key"})
        return await call_next(request)

    # ── Global error handler ────────────────────────
    @application.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error("Unhandled: %s %s: %s", request.method, request.url.path, exc, exc_info=True)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    # ── Register routes ─────────────────────────────
    from app.api.health import router as health_router
    from app.api.jobs import router as jobs_router
    from app.api.resumes import router as resumes_router
    from app.api.matches import router as matches_router
    from app.api.optimization import router as optimization_router
    from app.api.applications import router as applications_router
    from app.api.exports import router as exports_router

    application.include_router(health_router)
    application.include_router(jobs_router)
    application.include_router(resumes_router)
    application.include_router(matches_router)
    application.include_router(optimization_router)
    application.include_router(applications_router)
    application.include_router(exports_router)

    # ── Startup ─────────────────────────────────────
    @application.on_event("startup")
    def on_startup():
        create_tables()
        from app.services.cover_letter import CoverLetterService
        cl_svc = CoverLetterService(api_key=settings.anthropic_api_key)
        logger.info(
            "%s v%s started | AI: %s",
            settings.app_name, settings.app_version,
            "enabled" if cl_svc.has_ai else "template-only",
        )

    # ── Static files ────────────────────────────────
    static_dir = Path(__file__).parent.parent / "static"
    if static_dir.is_dir():
        application.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    return application


app = create_app()
