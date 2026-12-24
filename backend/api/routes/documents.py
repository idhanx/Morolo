"""List, inspect, redact, download and delete the signed-in user's documents."""

import asyncio
import logging
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.auth import get_current_user
from backend.api.deps import audit, find_owned_job, owned_job
from backend.api.file_validation import get_file_extension
from backend.api.middleware import READ_LIMIT, UPLOAD_LIMIT, limiter
from backend.api.schemas import (
    AuditLogResponse,
    DocumentSummary,
    DocumentText,
    PIIEntitySchema,
    RedactRequest,
    RiskScoreResponse,
    StatusResponse,
)
from backend.core.database import get_db
from backend.core.storage import get_storage_client
from backend.core.types import AuditAction, JobStatus, RiskBand
from backend.models.db_models import AuditLog, DocumentJob, PIIEntity, User
from backend.tasks.processing_tasks import redact_document_task

logger = logging.getLogger(__name__)
router = APIRouter(tags=["documents"])


async def _entities(db: AsyncSession, job: DocumentJob) -> list[PIIEntity]:
    query = select(PIIEntity).where(PIIEntity.job_id == job.id).order_by(PIIEntity.start_offset)
    return list((await db.execute(query)).scalars())


@router.get("/documents", response_model=list[DocumentSummary])
@limiter.limit(READ_LIMIT)
async def list_documents(
    request: Request,
    risk_band: RiskBand | None = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[DocumentJob]:
    """Your documents, newest first."""
    query = (
        select(DocumentJob)
        .where(DocumentJob.owner_id == user.id)
        .order_by(DocumentJob.created_at.desc())
        .limit(max(1, min(limit, 100)))
        .offset(max(0, offset))
    )
    if risk_band:
        query = query.where(DocumentJob.risk_band == risk_band.value)
    return list((await db.execute(query)).scalars())


@router.get("/status/{doc_id}", response_model=StatusResponse)
@limiter.limit(READ_LIMIT)
async def get_status(
    request: Request, job: DocumentJob = Depends(owned_job), db: AsyncSession = Depends(get_db)
) -> StatusResponse:
    """Progress, risk and detected types. Never includes document text."""
    counts: dict[str, int] = defaultdict(int)
    for entity in await _entities(db, job):
        counts[entity.entity_type] += 1
    details = job.details or {}
    return StatusResponse(
        doc_id=job.id,
        filename=job.filename,
        status=job.status,
        risk_score=job.risk_score,
        risk_band=job.risk_band,
        pii_summary=dict(counts),
        created_at=job.created_at,
        updated_at=job.updated_at,
        om_entity_fqn=job.om_entity_fqn,
        redacted_om_entity_fqn=job.redacted_om_entity_fqn,
        redacted_available=job.redacted_storage_key is not None,
        redaction_level=details.get("redaction_level"),
        scan_type=job.scan_type,
        page_count=details.get("page_count"),
        error=details.get("error") if job.status == JobStatus.FAILED.value else None,
    )


@router.get("/documents/{doc_id}/text", response_model=DocumentText)
@limiter.limit(READ_LIMIT)
async def get_text(
    request: Request,
    response: Response,
    job: DocumentJob = Depends(owned_job),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentText:
    """Original text with detected spans, and the redacted text. Each view is audited."""
    details = job.details or {}
    if "extracted_text" not in details:
        raise HTTPException(status.HTTP_409_CONFLICT, "Text is not available yet")
    entities = await _entities(db, job)
    body = DocumentText(
        original=details["extracted_text"],
        redacted=details.get("redacted_text"),
        entities=[PIIEntitySchema.model_validate(e, from_attributes=True) for e in entities],
    )
    audit(db, job, AuditAction.VIEW_TEXT, user, request)
    await db.commit()
    response.headers["Cache-Control"] = "no-store"
    return body


@router.get("/documents/{doc_id}/entities", response_model=list[PIIEntitySchema])
@limiter.limit(READ_LIMIT)
async def get_entities(
    request: Request, job: DocumentJob = Depends(owned_job), db: AsyncSession = Depends(get_db)
) -> list[PIIEntitySchema]:
    """Type, position and confidence of each detection, without the values."""
    return [PIIEntitySchema.model_validate(e, from_attributes=True) for e in await _entities(db, job)]


@router.get("/risk-score/{doc_id}", response_model=RiskScoreResponse)
@limiter.limit(READ_LIMIT)
async def get_risk_score(
    request: Request, job: DocumentJob = Depends(owned_job), db: AsyncSession = Depends(get_db)
) -> RiskScoreResponse:
    """Risk score with a breakdown per type."""
    if job.risk_score is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Risk score is not available yet")
    confidences: dict[str, list[float]] = defaultdict(list)
    for entity in await _entities(db, job):
        confidences[entity.entity_type].append(entity.confidence)
    return RiskScoreResponse(
        doc_id=job.id,
        filename=job.filename,
        risk_score=job.risk_score,
        risk_band=job.risk_band,
        total_entities=sum(map(len, confidences.values())),
        pii_breakdown={
            kind: {"count": len(c), "avg_confidence": round(sum(c) / len(c), 3)}
            for kind, c in confidences.items()
        },
    )


@router.get("/audit/{doc_id}", response_model=list[AuditLogResponse])
@limiter.limit(READ_LIMIT)
async def get_audit_log(
    request: Request, job: DocumentJob = Depends(owned_job), db: AsyncSession = Depends(get_db)
) -> list[AuditLog]:
    """Everything that happened to a document, oldest first."""
    query = select(AuditLog).where(AuditLog.job_id == job.id).order_by(AuditLog.timestamp)
    return list((await db.execute(query)).scalars())


@router.post("/redact", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(UPLOAD_LIMIT)
async def trigger_redaction(
    request: Request,
    body: RedactRequest,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Start redaction. The result is released only after a clean re-scan."""
    job = await find_owned_job(db, user, body.doc_id, lock=True)
    detected = job.risk_score is not None
    if not detected or job.status == JobStatus.REDACTING.value:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Document cannot be redacted while {job.status}"
        )
    previous = job.status
    job.status = JobStatus.REDACTING.value
    audit(db, job, AuditAction.REDACT, user, request, level=body.redaction_level.value)
    await db.commit()
    try:
        await asyncio.to_thread(
            redact_document_task.delay, str(body.doc_id), body.redaction_level.value
        )
    except Exception as e:
        logger.error("Could not queue redaction for %s: %s", body.doc_id, type(e).__name__)
        job.status = previous
        await db.commit()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Processing is unavailable. Please try again."
        ) from None
    return {"doc_id": str(body.doc_id), "message": "Redaction started"}


@router.get("/documents/{doc_id}/download")
@limiter.limit(READ_LIMIT)
async def download(
    request: Request,
    version: Literal["original", "redacted"] = "redacted",
    job: DocumentJob = Depends(owned_job),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Download a file through the API, so access is always checked and audited."""
    key = job.storage_key if version == "original" else job.redacted_storage_key
    if key is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Document has not been redacted yet")
    data = await asyncio.to_thread(get_storage_client().download_file, key)
    extension = get_file_extension(key)
    media_type = job.content_type if version == "original" else "application/pdf"
    name = f"{version}-{str(job.id)[:8]}{extension}"
    audit(db, job, AuditAction.DOWNLOAD, user, request, version=version)
    await db.commit()
    return Response(
        data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit(READ_LIMIT)
async def delete_document(
    request: Request, job: DocumentJob = Depends(owned_job), db: AsyncSession = Depends(get_db)
) -> Response:
    """Permanently remove both files, the text, detections, reports and audit entries."""
    storage = get_storage_client()
    # The redacted key is fixed per job, so remove it even if a worker has just written it.
    for key in (job.storage_key, f"documents/{job.id}/redacted.pdf"):
        await asyncio.to_thread(storage.delete_file, key)
    await db.delete(job)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
