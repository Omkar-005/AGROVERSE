import logging

from celery import shared_task
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import dispatcher
from .models import CoordinationEvent, EventDelivery

logger = logging.getLogger(__name__)


def process_event(event: CoordinationEvent) -> None:
    """Deliver to every handler exactly once. Raises if any handler fails (caller records it)."""
    for name, fn in dispatcher.handlers_for(event.event_type):
        # The claim and the handler's side effects share one transaction: both commit or
        # neither does, so a failed handler leaves no claim behind and can be retried.
        with transaction.atomic():
            try:
                with (
                    transaction.atomic()
                ):  # savepoint, so a duplicate does not poison the outer one
                    # The unique (event, handler) row is the idempotency key.
                    EventDelivery.objects.create(event=event, handler=name)
            except IntegrityError:
                logger.info("event %s already delivered to %s; skipping", event.id, name)
                continue
            fn(event)  # any error here, including IntegrityError, is a real failure


@shared_task(name="coordination.tasks.drain_outbox")
def drain_outbox(batch_size: int | None = None) -> int:
    """Drain pending events. Safe to run concurrently and repeatedly."""
    batch_size = batch_size or settings.OUTBOX_BATCH_SIZE
    done = 0
    with transaction.atomic():
        pending = list(
            CoordinationEvent.objects.select_for_update(skip_locked=True)
            .filter(processed_at__isnull=True, attempts__lt=settings.OUTBOX_MAX_ATTEMPTS)
            .order_by("created_at")[:batch_size]
        )
        for event in pending:
            try:
                process_event(event)
            except Exception as exc:  # noqa: BLE001 - one bad event must not stall the queue
                logger.exception("event %s failed", event.id)
                event.attempts += 1
                event.last_error = repr(exc)[:2000]
                event.save(update_fields=["attempts", "last_error", "updated_at"])
                continue
            event.processed_at = timezone.now()
            event.attempts += 1
            event.save(update_fields=["processed_at", "attempts", "updated_at"])
            done += 1
    return done
