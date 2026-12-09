import uuid

import pytest

from coordination import dispatcher, registry
from coordination.models import CoordinationEvent, EventDelivery
from coordination.outbox import emit
from coordination.tasks import drain_outbox

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean_handlers():
    dispatcher.clear_handlers()
    yield
    dispatcher.clear_handlers()


def test_drain_delivers_each_event_once_per_handler():
    seen = []
    dispatcher.register_handler("order.confirmed", "h1", lambda e: seen.append(("h1", e.id)))
    dispatcher.register_handler("order.confirmed", "h2", lambda e: seen.append(("h2", e.id)))
    ev = emit("order.confirmed", "kisanmandi", {"order": "x"}, "Order", uuid.uuid4())
    assert drain_outbox() == 1
    assert sorted(seen) == sorted([("h1", ev.id), ("h2", ev.id)])
    ev.refresh_from_db()
    assert ev.processed_at is not None
    assert EventDelivery.objects.filter(event=ev).count() == 2


def test_drain_is_idempotent_across_runs():
    calls = []
    dispatcher.register_handler("t", "h", lambda e: calls.append(e.id))
    emit("t", "kisanmandi")
    drain_outbox()
    assert drain_outbox() == 0
    assert len(calls) == 1


def test_reprocessing_a_processed_event_does_not_redeliver():
    """Simulates a crash after delivery but before processed_at was committed."""
    calls = []
    dispatcher.register_handler("t", "h", lambda e: calls.append(e.id))
    ev = emit("t", "kisanmandi")
    drain_outbox()
    CoordinationEvent.objects.filter(pk=ev.pk).update(processed_at=None)
    drain_outbox()
    assert len(calls) == 1
    ev.refresh_from_db()
    assert ev.processed_at is not None


def test_failing_handler_is_recorded_and_does_not_block_others():
    ok = []

    def boom(e):
        raise RuntimeError("nope")

    dispatcher.register_handler("bad", "boom", boom)
    dispatcher.register_handler("good", "ok", lambda e: ok.append(e.id))
    bad = emit("bad", "kisanmandi")
    good = emit("good", "kisanmandi")
    assert drain_outbox() == 1
    assert ok == [good.id]
    bad.refresh_from_db()
    assert bad.processed_at is None
    assert bad.attempts == 1
    assert "nope" in bad.last_error
    # A failed handler's delivery claim is rolled back, so a retry can succeed.
    assert not EventDelivery.objects.filter(event=bad).exists()


def test_event_with_no_handlers_is_marked_processed():
    ev = emit("nobody.listens", "kisanmandi")
    drain_outbox()
    ev.refresh_from_db()
    assert ev.processed_at is not None


def test_events_stop_retrying_after_max_attempts(settings):
    settings.OUTBOX_MAX_ATTEMPTS = 2

    def boom(e):
        raise RuntimeError("x")

    dispatcher.register_handler("bad", "boom", boom)
    ev = emit("bad", "kisanmandi")
    drain_outbox()
    drain_outbox()
    drain_outbox()
    ev.refresh_from_db()
    assert ev.attempts == 2


def test_duplicate_handler_registration_is_refused():
    dispatcher.register_handler("t", "h", lambda e: None)
    with pytest.raises(ValueError):
        dispatcher.register_handler("t", "h", lambda e: None)


def test_service_registry_roundtrip():
    def svc(x):
        return x * 2

    registry.register("testmod", "double", svc)
    registry.register("testmod", "double", svc)  # same callable is idempotent
    assert registry.call("testmod", "double", x=4) == 8
    assert "testmod.double" in registry.registered()
    with pytest.raises(ValueError):
        registry.register("testmod", "double", lambda x: x)
    with pytest.raises(registry.ServiceNotRegistered):
        registry.get("testmod", "missing")


def test_handler_integrity_error_is_a_failure_not_a_duplicate():
    """A handler's own IntegrityError must not be mistaken for 'already delivered'."""
    from django.db import IntegrityError

    def boom(e):
        raise IntegrityError("handler bug")

    dispatcher.register_handler("t", "h", boom)
    ev = emit("t", "kisanmandi")
    drain_outbox()
    ev.refresh_from_db()
    assert ev.processed_at is None
    assert ev.attempts == 1
    assert "handler bug" in ev.last_error
