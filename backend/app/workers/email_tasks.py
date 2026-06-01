import logging

from app.core.db import SessionLocal
from app.models.deal import Deal
from app.services import resend_client
from app.services.email_ingest import ingest_email
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="email.process_inbound")
def process_inbound_email(deal_id: str, payload: dict) -> str | None:
    """Ingest a normalized inbound email for a deal. Returns the email id."""
    # Webhook delivers metadata only; pull body/headers/attachment URLs from the API.
    payload = resend_client.hydrate(payload)
    db = SessionLocal()
    try:
        deal = db.get(Deal, deal_id)
        if deal is None:
            logger.warning("Inbound email for unknown deal_id=%s", deal_id)
            return None
        email = ingest_email(db, deal, payload)
        return str(email.id)
    finally:
        db.close()
