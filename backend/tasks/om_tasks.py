"""Celery task that mirrors documents into OpenMetadata, when it is configured."""

import logging

from sqlalchemy import select

from backend.core.types import AuditAction
from backend.models.db_models import PIIEntity
from backend.services import om_integration
from backend.tasks.celery_app import celery_app
from backend.tasks.db import audit, get_job, get_session

logger = logging.getLogger(__name__)


def enqueue_om(job_id: str, redaction_level: str | None = None) -> None:
    """Queue ingestion. OpenMetadata problems never affect the document itself."""
    if not om_integration.is_enabled():
        return
    try:
        ingest_to_openmetadata_task.delay(job_id, redaction_level)
    except Exception as e:
        logger.error("Could not queue OpenMetadata ingestion: %s", type(e).__name__)


@celery_app.task(
    autoretry_for=(Exception,),
    max_retries=5,
    retry_backoff=30,
    retry_backoff_max=600,
    time_limit=600,
)
def ingest_to_openmetadata_task(job_id: str, redaction_level: str | None = None) -> None:
    """Register the original or, given a level, the redacted copy with lineage."""
    service = om_integration.get_om_service()
    with get_session() as session:
        job = get_job(session, job_id)
        if not job:
            return
        types = list(
            session.scalars(
                select(PIIEntity.entity_type).where(PIIEntity.job_id == job.id).distinct()
            )
        )
        original = service.register_document(
            job_id, job.storage_key, job.risk_score or 0.0, job.risk_band or "LOW", types
        )
        job.om_entity_fqn = original["fqn"]
        if redaction_level:
            redacted = service.register_document(
                job_id, job.redacted_storage_key, 0.0, "LOW", [], redaction_level
            )
            service.add_lineage(original["id"], redacted["id"], redaction_level)
            job.redacted_om_entity_fqn = redacted["fqn"]
        audit(session, job, AuditAction.INGEST_TO_OM, redacted=bool(redaction_level))
        session.commit()
