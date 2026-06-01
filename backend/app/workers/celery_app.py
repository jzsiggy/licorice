from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "licorice",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.email_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    # In dev/PoC, run tasks inline so the webhook works without a separate worker.
    task_always_eager=settings.celery_eager,
    task_eager_propagates=settings.celery_eager,
    # Production broker hardening (e.g. Upstash Redis over TLS):
    # retry the broker connection on boot, cap result-backend growth, and give
    # in-flight tasks a sane redelivery window.
    broker_connection_retry_on_startup=True,
    result_expires=3600,
    broker_transport_options={"visibility_timeout": 3600},
)
