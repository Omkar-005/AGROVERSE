"""Event handlers. Modules register handlers by event type; the drain task fans events out."""

from collections import defaultdict
from collections.abc import Callable

from .models import CoordinationEvent

Handler = Callable[[CoordinationEvent], None]
_handlers: dict[str, list[tuple[str, Handler]]] = defaultdict(list)


def register_handler(event_type: str, name: str, fn: Handler) -> None:
    """name must be unique per event type; it is the idempotency key together with the event id."""
    if any(n == name for n, _ in _handlers[event_type]):
        raise ValueError(f"handler {name} already registered for {event_type}")
    _handlers[event_type].append((name, fn))


def handlers_for(event_type: str) -> list[tuple[str, Handler]]:
    return list(_handlers.get(event_type, []))


def clear_handlers() -> None:  # tests only
    _handlers.clear()
