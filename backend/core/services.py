"""Core services other apps call."""

import logging
import urllib.request

from django.conf import settings

from .models import AuditLog, Notification

logger = logging.getLogger(__name__)


def audit(actor, action, target_type, target_id, reason_code="", **metadata) -> AuditLog:
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        reason_code=reason_code,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata,
    )


def notify(user, kind, title, body="", **payload) -> Notification:
    """In-app notification, plus an ntfy push if NTFY_BASE_URL is configured.

    ntfy is self-hostable and needs no account. With no URL set it only logs.
    """
    n = Notification.objects.create(user=user, kind=kind, title=title, body=body, payload=payload)
    _ntfy_push(user, title, body)
    return n


def _ntfy_push(user, title, body):
    base = settings.NTFY_BASE_URL
    if not base:
        logger.info("notify(%s): %s (ntfy not configured)", user.phone, title)
        return
    topic = f"agroverse-{user.id}"
    req = urllib.request.Request(
        f"{base.rstrip('/')}/{topic}",
        data=(body or title).encode(),
        headers={"Title": title.encode("utf-8", "ignore").decode("latin-1", "ignore")},
        method="POST",
    )
    try:
        urllib.request.urlopen(req, timeout=3)  # noqa: S310
    except OSError:
        logger.warning("ntfy push failed for %s", user.phone, exc_info=True)
