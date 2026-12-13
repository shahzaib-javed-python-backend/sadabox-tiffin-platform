import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone

from meals.models import WhatsAppNotificationLog

logger = logging.getLogger(__name__)


def queue_message(recipient, message, order=None):
    """Persist first so notifications are not lost when the provider is unavailable."""
    log = WhatsAppNotificationLog.objects.create(
        recipient=recipient, message_body=message, order=order
    )
    return send_queued_message(log)


def send_queued_message(log):
    if not settings.WHATSAPP_API_URL or not settings.WHATSAPP_API_KEY:
        return log
    payload = json.dumps(
        {"to": log.recipient, "message": log.message_body, "sender_id": settings.WHATSAPP_SENDER_ID}
    ).encode("utf-8")
    try:
        request = Request(
            settings.WHATSAPP_API_URL,
            data=payload,
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP_API_KEY}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=8) as response:
            log.provider_response = response.read(4000).decode("utf-8", errors="replace")
            log.status = WhatsAppNotificationLog.Status.SENT
            log.sent_at = timezone.now()
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("WhatsApp provider request failed for notification %s: %s", log.pk, exc)
        log.provider_response = str(exc)[:4000]
        log.status = WhatsAppNotificationLog.Status.QUEUED_OFFLINE
    log.save(update_fields=["provider_response", "status", "sent_at"])
    return log


def send_pending_messages(limit=50):
    sent = 0
    for log in WhatsAppNotificationLog.objects.filter(
        status=WhatsAppNotificationLog.Status.QUEUED_OFFLINE
    ).order_by("created_at")[:limit]:
        previous = log.status
        send_queued_message(log)
        sent += log.status == WhatsAppNotificationLog.Status.SENT and previous != log.status
    return sent
