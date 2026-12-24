"""Celery application."""

from celery import Celery

from backend.core.config import settings

celery_app = Celery(
    "morolo",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["backend.tasks.processing_tasks", "backend.tasks.om_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    result_expires=3600,
    timezone="UTC",
    # Acknowledge late and re-queue on worker loss: tasks are safe to run twice.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Longer than the longest task limit, so Redis does not redeliver running jobs.
    broker_transport_options={"visibility_timeout": 3600},
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    task_default_queue="morolo.default",
    task_always_eager=settings.CELERY_TASK_ALWAYS_EAGER,
)
