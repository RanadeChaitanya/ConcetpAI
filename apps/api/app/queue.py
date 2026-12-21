"""The queue between the API and the orchestrator. The API only knows the name of the job."""

import structlog
from celery import Celery
from kombu.exceptions import OperationalError

from app.settings import Settings

EXECUTE_RUN = "runs.execute"

log = structlog.get_logger()


def make_celery(settings: Settings) -> Celery:
    celery = Celery("concept-learn", broker=settings.redis_url)
    celery.conf.update(
        task_default_queue="runs",
        task_ignore_result=True,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
    )
    return celery


def enqueue_run(celery: Celery, run_id: str) -> None:
    try:
        celery.send_task(EXECUTE_RUN, args=[run_id], retry=False)
    except OperationalError:
        # The run is stored already, and the worker's sweep finds runs without a message.
        log.warning("enqueue_failed", run_id=run_id)
