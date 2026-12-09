from django.db import models
from django.db.models import Q

from core.models import BaseModel


class CoordinationEvent(BaseModel):
    """Transactional outbox. Modules write cross-module effects here, in the caller's
    transaction; the drain task delivers them to registered handlers afterwards."""

    event_type = models.CharField(max_length=80, db_index=True)
    source_module = models.CharField(max_length=40)
    aggregate_type = models.CharField(max_length=60, blank=True)
    aggregate_id = models.UUIDField(null=True, blank=True)
    payload = models.JSONField(default=dict)
    available_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["available_at"],
                name="outbox_pending_idx",
                condition=Q(processed_at__isnull=True),
            )
        ]


class EventDelivery(BaseModel):
    """One row per (event, handler). The unique constraint makes the drain idempotent:
    re-running it, or two workers racing, can never deliver the same event twice."""

    event = models.ForeignKey(
        CoordinationEvent, on_delete=models.CASCADE, related_name="deliveries"
    )
    handler = models.CharField(max_length=120)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "handler"], name="delivery_once_per_handler")
        ]
