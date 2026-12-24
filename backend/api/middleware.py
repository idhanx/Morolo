"""CORS, rate limiting and request logging."""

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from backend.core.config import settings

logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address, storage_uri=settings.RATE_LIMIT_STORAGE)

UPLOAD_LIMIT = f"{settings.RATE_LIMIT_UPLOADS_PER_MINUTE}/minute"
READ_LIMIT = f"{settings.RATE_LIMIT_STATUS_PER_MINUTE}/minute"
LOGIN_LIMIT = "10/minute"


def configure_middleware(app: FastAPI) -> None:
    """Attach middleware and the rate-limit handler."""
    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    async def rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            {"detail": "Too many requests. Please wait a minute and try again."},
            status_code=429,
            headers={"Retry-After": "60"},
        )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        request_id = uuid.uuid4().hex
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "[%s] %s %s - %s", request_id, request.method, request.url.path, response.status_code
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_ORIGIN],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Content-Disposition"],
    )
