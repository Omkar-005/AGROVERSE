"""In-app notifications, written through the coordination outbox.

A module (or core) calls `notify_users(...)` inside the transaction of the action it describes.
That writes one `CoordinationEvent`; the drain task hands it to `on_notification_event`, which
creates the `Notification` rows. A module never touches the Notification table directly, and the
outbox's (event, handler) uniqueness plus the table's (source_event, recipient) uniqueness make a
retried event harmless.

Rows store a kind code and parameters, not text, so each reader sees their own language.
Parameters are limited to a short allow-list of plain values: no phone number, PIN, document
content or free text from a user can be put in.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import timedelta

from django.utils import timezone

from coordination import dispatcher, outbox

from .models import Notification

logger = logging.getLogger(__name__)

EVENT_TYPE = "notification.create"
HANDLER_NAME = "core.create_notifications"
RETENTION_DAYS = 90

# kind code -> the link type it opens. The frontend maps (link_type, link_id) to a route.
KINDS: dict[str, str] = {
    "offer.received": "offer",
    "offer.countered": "offer",
    "offer.accepted": "order",
    "offer.rejected": "offer",
    "offer.withdrawn": "offer",
    "order.placed": "order",
    "order.confirmed": "order",
    "order.advance_received": "order",
    "order.payment_recorded": "order",
    "order.payment_acknowledged": "order",
    "order.dispatched": "order",
    "order.delivered": "order",
    "order.completed": "order",
    "order.cancelled": "order",
    "booking.requested": "booking",
    "booking.confirmed": "booking",
    "booking.refused": "booking",
    "booking.cancelled": "booking",
    "booking.payment_recorded": "booking",
    "document.read_by_admin": "document",
    "fpo.invited": "membership",
    "fpo.consent_granted": "membership",
    "fpo.consent_revoked": "membership",
    "schemes.newly_eligible": "schemes",
}

# Values a notification may carry. Anything else is refused, so a phone number or a PIN cannot
# be added to a notification by accident.
ALLOWED_PARAMS = {
    "actor",  # a display name shown to the other party anyway
    "crop",  # crop code, translated by the reader's app
    "quantity",
    "unit",  # unit code
    "amount",
    "percent",
    "resource",  # resource name the owner already published
    "fpo",  # FPO name
    "count",
    "scheme_codes",
    "doc_type",  # document type code only
}
_FORBIDDEN_FRAGMENTS = ("phone", "pin", "password", "token", "reason", "upi")


class NotificationError(ValueError):
    pass


def _clean_params(params: dict) -> dict:
    clean = {}
    for key, value in (params or {}).items():
        if key not in ALLOWED_PARAMS or any(f in key for f in _FORBIDDEN_FRAGMENTS):
            raise NotificationError(f"Notification parameter {key!r} is not allowed.")
        if isinstance(value, (list, tuple)):
            if not all(isinstance(v, (str, int)) for v in value):
                raise NotificationError(f"Notification parameter {key!r} must be plain values.")
            clean[key] = list(value)
        elif isinstance(value, (str, int)) or value is None:
            clean[key] = value
        else:
            clean[key] = str(value)
    return clean


def notify_users(
    kind: str,
    recipients: Iterable,
    *,
    source_module: str,
    link_id=None,
    params: dict | None = None,
) -> None:
    """Queue one notification per distinct recipient. Call inside the action's transaction."""
    if kind not in KINDS:
        raise NotificationError(f"Unknown notification kind {kind!r}.")
    ids = []
    for r in recipients:
        rid = getattr(r, "pk", r)
        if rid is not None and str(rid) not in ids:
            ids.append(str(rid))
    if not ids:
        return
    outbox.emit(
        EVENT_TYPE,
        source_module,
        {
            "kind": kind,
            "recipient_ids": ids,
            "link_type": KINDS[kind],
            "link_id": str(link_id) if link_id else "",
            "params": _clean_params(params or {}),
        },
        aggregate_type=KINDS[kind],
        aggregate_id=link_id or None,
    )


def on_notification_event(event) -> None:
    p = event.payload
    link_id = p.get("link_id") or None
    rows = [
        Notification(
            recipient_id=rid,
            kind=p["kind"],
            params=p.get("params", {}),
            link_type=p.get("link_type", ""),
            link_id=link_id,
            source_event=event.id,
        )
        for rid in p["recipient_ids"]
    ]
    # ignore_conflicts: the (source_event, recipient) constraint is the backstop if the same
    # event were ever handled twice.
    Notification.objects.bulk_create(rows, ignore_conflicts=True)


def register() -> None:
    """Idempotent: safe to call again after a test cleared the registry."""
    if not any(n == HANDLER_NAME for n, _ in dispatcher.handlers_for(EVENT_TYPE)):
        dispatcher.register_handler(EVENT_TYPE, HANDLER_NAME, on_notification_event)


def delete_old_read(days: int = RETENTION_DAYS) -> int:
    cutoff = timezone.now() - timedelta(days=days)
    deleted, _ = Notification.objects.filter(read_at__isnull=False, read_at__lt=cutoff).delete()
    return deleted
