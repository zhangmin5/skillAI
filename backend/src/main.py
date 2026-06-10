"""SkillAI Backend — FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis import asyncio as aioredis
from starlette.middleware.base import BaseHTTPMiddleware

from src.api.v1.router import api_router
from src.config import get_settings
from src.core.rate_limit import RateLimiter
from src.database import engine
from src.gateway.tracker import TokenTracker
from src.utils.exceptions import AppException, RateLimitError
from src.utils.logger import get_logger, setup_logging

settings = get_settings()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown hooks."""
    # ── Startup ───────────────────────────────────────────────
    setup_logging()
    logger.info("skillai_starting", version=settings.app_version, debug=settings.debug)

    # Redis connection
    redis_kwargs: dict = {"decode_responses": True}
    if settings.redis_password:
        redis_kwargs["password"] = settings.redis_password
    app.state.redis = aioredis.from_url(str(settings.redis_url), **redis_kwargs)
    logger.info("redis_connected", url=str(settings.redis_url))

    # Token tracker
    app.state.token_tracker = TokenTracker()

    # Rate limiter
    app.state.rate_limiter = RateLimiter(app.state.redis)

    logger.info("skillai_ready", api_prefix=settings.api_prefix)
    yield

    # ── Shutdown ──────────────────────────────────────────────
    await app.state.redis.close()
    await engine.dispose()
    logger.info("skillai_stopped")


def create_app() -> FastAPI:
    """Application factory."""
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="AI Skill Middle Platform — 统一管理、编排和监控 AI 技能",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ── Middleware ─────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rate-limit middleware
    class RateLimitMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            # Skip non-API paths (health, docs, etc.)
            if not request.url.path.startswith(settings.api_prefix):
                return await call_next(request)

            # If rate_limiter is not initialised (e.g. tests without lifespan), skip
            limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
            if limiter is None:
                return await call_next(request)

            # Build identifier: prefer API key prefix, else client IP
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer sk-"):
                identifier = f"key:{auth_header[7:15]}"
            else:
                identifier = f"ip:{request.client.host if request.client else 'unknown'}"

            try:
                if await limiter.is_rate_limited(
                    identifier, limit=settings.rate_limit_per_minute
                ):
                    raise RateLimitError()
            except RateLimitError:
                raise
            except Exception:
                # Redis unavailable or other error — skip rate limiting,
                # do not block the request.
                logger.warning("rate_limit_skip", error="redis unavailable or error")

            return await call_next(request)

    app.add_middleware(RateLimitMiddleware)

    # ── Exception handlers ────────────────────────────────────
    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "detail": exc.detail,
                "error_code": exc.error_code,
            },
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        logger.error("unhandled_exception", path=request.url.path, error=str(exc), exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "detail": "Internal server error",
                "error_code": "INTERNAL_ERROR",
            },
        )

    # ── Routes ────────────────────────────────────────────────
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/health", tags=["Health"])
    async def health_check():
        return {"status": "ok", "version": settings.app_version}

    @app.get("/", tags=["Root"])
    async def root():
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health",
        }

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
    )
