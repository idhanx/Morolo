"""Shared route dependencies."""

from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.auth import get_current_user
from backend.core.database import get_db
from backend.core.types import AuditAction
from backend.models.db_models import AuditLog, DocumentJob, User


async def find_owned_job(
    db: AsyncSession, user: User, doc_id: UUID, lock: bool = False
) -> DocumentJob:
    """Load a document of this user. Someone else's document looks like a missing one."""
    query = select(DocumentJob).where(DocumentJob.id == doc_id, DocumentJob.owner_id == user.id)
    job = (await db.execute(query.with_for_update() if lock else query)).scalar_one_or_none()
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return job


async def owned_job(
    doc_id: UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DocumentJob:
    """Path dependency form of :func:`find_owned_job`."""
    return await find_owned_job(db, user, doc_id)


def audit(
    db: AsyncSession, job: DocumentJob, action: AuditAction, user: User, request: Request, **details
) -> None:
    """Add an audit entry to the current transaction."""
    db.add(
        AuditLog(
            job_id=job.id,
            action=action.value,
            actor=user.username,
            details=details,
            ip_address=request.client.host if request.client else None,
        )
    )
