"""Document pipeline: extract text, detect personal data, redact and verify.

Each task is safe to run twice. A job is marked FAILED only after its last retry.
"""

import logging

from celery import Task
from sqlalchemy import delete, select

from backend.core.storage import get_storage_client
from backend.core.types import AuditAction, JobStatus, RedactionLevel, ScanType
from backend.models.db_models import PIIEntity, RedactionReport
from backend.services import pii_detector
from backend.services.document_processor import DocumentProcessor, UnreadableDocumentError
from backend.services.pdf_writer import text_to_pdf
from backend.services.redaction_engine import RedactionEngine, RedactionIncompleteError
from backend.tasks.celery_app import celery_app
from backend.tasks.db import audit, get_job, get_session

logger = logging.getLogger(__name__)

# Errors a retry cannot fix; their messages are safe to show to users.
PERMANENT = (UnreadableDocumentError, RedactionIncompleteError)


class PipelineTask(Task):
    """Retries temporary errors and records the final failure on the job."""

    autoretry_for = (Exception,)
    dont_autoretry_for = PERMANENT
    max_retries = 3
    retry_backoff = 5
    retry_backoff_max = 300
    retry_jitter = True
    soft_time_limit = 840
    time_limit = 900

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Called once, after retries are used up."""
        logger.error("Task %s failed for job %s: %s", self.name, args[0], type(exc).__name__)
        message = str(exc) if isinstance(exc, PERMANENT) else "Processing failed. Please try again."
        with get_session() as session:
            if job := get_job(session, args[0]):
                job.status = JobStatus.FAILED.value
                job.details = {**(job.details or {}), "error": message}
                audit(session, job, AuditAction.FAILED, task=self.name.rsplit(".", 1)[-1])
                session.commit()


@celery_app.task(base=PipelineTask)
def extract_text_task(job_id: str) -> None:
    """Extract text from the uploaded document."""
    with get_session() as session:
        job = get_job(session, job_id)
        if job and job.status == JobStatus.PII_DETECTING.value:
            # A previous run finished but could not queue the next step.
            detect_pii_task.delay(job_id)
            return
        if not job or job.status not in (JobStatus.PENDING.value, JobStatus.EXTRACTING.value):
            return
        job.status = JobStatus.EXTRACTING.value
        storage_key, filename = job.storage_key, job.filename
        session.commit()

    extracted = DocumentProcessor().extract_text(
        get_storage_client().download_file(storage_key), filename
    )

    with get_session() as session:
        if not (job := get_job(session, job_id)):
            return
        job.scan_type = extracted.scan_type.value
        job.details = {
            **(job.details or {}),
            "extracted_text": extracted.text,
            "page_count": extracted.page_count,
            "char_count": extracted.char_count,
        }
        job.status = JobStatus.PII_DETECTING.value
        audit(session, job, AuditAction.EXTRACT_TEXT, pages=extracted.page_count)
        session.commit()
    detect_pii_task.delay(job_id)


@celery_app.task(base=PipelineTask)
def detect_pii_task(job_id: str) -> None:
    """Detect personal data in the extracted text and score the risk."""
    with get_session() as session:
        job = get_job(session, job_id)
        if not job or job.status != JobStatus.PII_DETECTING.value:
            return
        result = pii_detector.get_detector().detect(
            job.details["extracted_text"], ocr=job.scan_type != ScanType.TEXT.value
        )
        session.execute(delete(PIIEntity).where(PIIEntity.job_id == job.id))
        session.add_all(
            PIIEntity(
                job_id=job.id,
                entity_type=e.entity_type,
                start_offset=e.start_offset,
                end_offset=e.end_offset,
                confidence=e.confidence,
                subtype=e.subtype,
            )
            for e in result.entities
        )
        job.risk_score = result.risk_score
        job.risk_band = result.risk_band.value
        job.details = {**job.details, "risk_explanation": result.risk_explanation}
        job.status = JobStatus.PII_DETECTED.value
        audit(session, job, AuditAction.DETECT_PII, entities=len(result.entities))
        session.commit()

    from backend.tasks.om_tasks import enqueue_om

    enqueue_om(job_id)


@celery_app.task(base=PipelineTask)
def redact_document_task(job_id: str, redaction_level: str) -> None:
    """Redact, re-scan the output, and store it only if nothing is left."""
    level = RedactionLevel(redaction_level)
    with get_session() as session:
        job = get_job(session, job_id)
        if not job or job.status != JobStatus.REDACTING.value:
            return
        text = job.details["extracted_text"]
        rows = session.scalars(select(PIIEntity).where(PIIEntity.job_id == job.id))
        entities = [
            pii_detector.PIIEntity(
                e.entity_type, e.start_offset, e.end_offset, e.confidence, e.subtype
            )
            for e in rows
        ]
        engine = RedactionEngine()
        ocr = job.scan_type != ScanType.TEXT.value
        result, entities = engine.redact_and_verify(
            text, entities, level, lambda t: pii_detector.get_detector().detect(t, ocr=ocr).entities
        )
        key = f"documents/{job.id}/redacted.pdf"
        get_storage_client().upload_file(key, text_to_pdf(result.redacted_text), "application/pdf")

        before = job.risk_score or 0.0
        report = engine.generate_report(
            job_id=job.id,
            filename=job.filename,
            redaction_level=level,
            result=result,
            entities=entities,
            risk_score_before=before,
            risk_score_after=0.0,  # redact_and_verify raises if anything is still detectable
        )
        session.add(
            RedactionReport(
                job_id=job.id,
                redaction_level=level.value,
                redacted_storage_key=key,
                report_json=report,
                total_entities_redacted=result.entities_redacted,
                risk_score_before=before,
                risk_score_after=0.0,
            )
        )
        job.redacted_storage_key = key
        job.details = {
            **job.details,
            "redacted_text": result.redacted_text,
            "redaction_level": level.value,
        }
        job.status = JobStatus.COMPLETED.value
        audit(
            session, job, AuditAction.REDACT,
            event="verified", level=level.value, entities=result.entities_redacted,
        )
        session.commit()

    from backend.tasks.om_tasks import enqueue_om

    enqueue_om(job_id, level.value)
