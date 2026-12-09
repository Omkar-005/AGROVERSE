from .models import CoordinationEvent


def emit(event_type, source_module, payload=None, aggregate_type="", aggregate_id=None):
    """Write an event. Call inside the same transaction as the state change it describes."""
    return CoordinationEvent.objects.create(
        event_type=event_type,
        source_module=source_module,
        payload=payload or {},
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
    )
