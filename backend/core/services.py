"""Core services other apps call."""

from .models import AuditLog


def audit(actor, action, target_type, target_id, reason_code="", **metadata) -> AuditLog:
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        reason_code=reason_code,
        target_type=target_type,
        target_id=target_id,
        metadata=metadata,
    )
