"""Upload documents, or load a built-in synthetic sample."""

import asyncio
import hashlib
import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.auth import get_current_user
from backend.api.deps import audit
from backend.api.file_validation import get_file_extension, validate_file
from backend.api.middleware import UPLOAD_LIMIT, limiter
from backend.api.schemas import Sample, UploadResponse
from backend.core.config import settings
from backend.core.database import get_db
from backend.core.storage import get_storage_client
from backend.core.types import AuditAction, JobStatus
from backend.models.db_models import DocumentJob, User
from backend.samples import SAMPLES, sample_path
from backend.tasks.processing_tasks import extract_text_task

logger = logging.getLogger(__name__)
router = APIRouter(tags=["upload"])

CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


async def _ingest(
    request: Request, db: AsyncSession, user: User, filename: str, data: bytes
) -> UploadResponse:
    """Store a file, create its job and start processing. Repeats return the existing job."""
    file_hash = hashlib.sha256(data).hexdigest()
    user_id = user.id
    same_file = select(DocumentJob).where(
        DocumentJob.owner_id == user_id, DocumentJob.file_hash == file_hash
    )

    def existing(job: DocumentJob) -> UploadResponse:
        return UploadResponse(
            doc_id=str(job.id),
            filename=job.filename,
            status=job.status,
            message="You already uploaded this file.",
        )

    if job := (await db.execute(same_file)).scalar_one_or_none():
        return existing(job)

    extension = get_file_extension(filename)
    job_id = uuid4()
    job = DocumentJob(
        id=job_id,
        owner_id=user_id,
        filename=filename[-255:],
        file_size=len(data),
        file_hash=file_hash,
        content_type=CONTENT_TYPES[extension],
        storage_key=f"documents/{job_id}/original{extension}",
        status=JobStatus.PENDING.value,
    )
    storage = await asyncio.to_thread(get_storage_client)
    storage_key = job.storage_key
    await asyncio.to_thread(storage.upload_file, storage_key, data, job.content_type)
    try:
        db.add(job)
        await db.flush()
        audit(db, job, AuditAction.UPLOAD, user, request, file_size=len(data))
        await db.commit()
    except IntegrityError:
        # The same file was uploaded twice at once; the other request won.
        await db.rollback()
        await asyncio.to_thread(storage.delete_file, storage_key)
        return existing((await db.execute(same_file)).scalar_one())

    try:
        await asyncio.to_thread(extract_text_task.delay, str(job_id))
    except Exception as e:
        logger.error("Could not queue job %s: %s", job_id, type(e).__name__)
        await db.delete(job)
        await db.commit()
        await asyncio.to_thread(storage.delete_file, storage_key)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Processing is unavailable. Please try again."
        ) from None

    return UploadResponse(
        doc_id=str(job_id),
        filename=job.filename,
        status=JobStatus.PENDING,
        message="Uploaded. Processing has started.",
    )


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(UPLOAD_LIMIT)
async def upload_document(
    request: Request,
    file: UploadFile,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UploadResponse:
    """Upload a PDF, DOCX, PNG or JPG. Poll /status/{doc_id} for progress."""
    if settings.DEMO_MODE:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The demo accepts built-in samples only")
    data = await validate_file(file)
    return await _ingest(request, db, user, file.filename or "document", data)


@router.get("/samples", response_model=list[Sample])
async def list_samples() -> list[Sample]:
    """Built-in synthetic documents."""
    return [Sample(name=name, description=text) for name, text in SAMPLES.items()]


@router.post(
    "/samples/{name}", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED
)
@limiter.limit(UPLOAD_LIMIT)
async def load_sample(
    request: Request,
    name: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UploadResponse:
    """Process a built-in sample as if it had been uploaded."""
    if name not in SAMPLES:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sample not found")
    return await _ingest(request, db, user, name, sample_path(name).read_bytes())
