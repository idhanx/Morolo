"""Synchronous database access for Celery workers."""

from functools import lru_cache
from uuid import UUID

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.core.config import settings
from backend.core.types import AuditAction
from backend.models.db_models import AuditLog, DocumentJob


@lru_cache(maxsize=1)
def _session_factory() -> sessionmaker:
    url = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql+psycopg2://")
    return sessionmaker(bind=create_engine(url, pool_pre_ping=True))


def get_session() -> Session:
    """New session; use as a context manager."""
    return _session_factory()()


def get_job(session: Session, job_id: str) -> DocumentJob | None:
    """Load and lock a job. Returns None if it was deleted while queued."""
    return session.get(DocumentJob, UUID(job_id), with_for_update=True)


def audit(session: Session, job: DocumentJob, action: AuditAction, **details) -> None:
    """Add a system audit entry to the current transaction."""
    session.add(AuditLog(job_id=job.id, action=action.value, actor="system", details=details))
