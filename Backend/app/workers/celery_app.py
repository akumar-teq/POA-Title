from celery import Celery
from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "poa_title",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="America/Chicago",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_max_retries=settings.queue_max_retries,
    task_default_retry_delay=settings.queue_retry_backoff,
    task_routes={
        "app.workers.tasks.process_search_job": {"queue": "search"},
    },
)
