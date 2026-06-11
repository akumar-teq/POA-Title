from app.workers.tasks import process_search_job
from loguru import logger


def enqueue_search_job(reference_id: str, job_id: str, payload: dict, tenant_id: str) -> str:
    task = process_search_job.apply_async(
        kwargs={
            "reference_id": reference_id,
            "job_id": job_id,
            "payload": payload,
            "tenant_id": tenant_id,
        },
        task_id=reference_id,
    )
    logger.info(f"Job enqueued | reference_id={reference_id} | task_id={task.id}")
    return task.id
