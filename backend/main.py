"""Morolo API. Run ``alembic upgrade head`` before starting it."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.api.middleware import configure_middleware
from backend.api.routes import auth, documents, health, upload
from backend.core.config import settings

logging.basicConfig(
    level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the application."""
    app = FastAPI(
        title="Morolo",
        description="Finds and redacts Indian IDs and contact details in documents.",
        version="1.1.0",
    )
    configure_middleware(app)
    for module in (auth, upload, documents, health):
        app.include_router(module.router)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled error on %s", request.url.path, exc_info=exc)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    return app


app = create_app()
