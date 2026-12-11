"""CI proof that the outbox drains by itself, with no manual call.

Run while `celery -A config worker -B` is up. Completes a harvest through the real endpoint, checks
the `harvest.completed` event is still PENDING and no residue batch exists yet (so nothing drained
it synchronously: the proof cannot pass vacuously), then waits and checks that the batch appears
and the event is marked processed. This file must never call `drain_outbox`; the workflow
greps for it.

Usage: python scripts/ci_prove_auto_drain.py [window_seconds]   (exit 0 = drained by beat)"""

import os
import sys
import time

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from coordination.models import CoordinationEvent  # noqa: E402
from tests.test_avsheshsetu import BATCHES, complete, make_plan, setup_farmer  # noqa: E402

WINDOW = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
INTERVAL = settings.CELERY_BEAT_SCHEDULE["drain-coordination-outbox"]["schedule"]
assert not settings.CELERY_TASK_ALWAYS_EAGER, "eager mode would hide the real worker path"


def fail(msg: str) -> None:
    print(f"AUTO-DRAIN PROOF FAILED: {msg}")
    sys.exit(1)


for attempt in range(1, 4):
    farmer, (north, river) = setup_farmer()
    client = APIClient()
    client.force_authenticate(user=farmer.user)
    plan = make_plan(client)
    done = complete(client, plan["id"], [(north, "30"), (river, "12.5")])
    if done.status_code != 201:
        fail(f"complete-harvest returned {done.status_code}: {done.content!r}")
    event = CoordinationEvent.objects.filter(event_type="harvest.completed").latest("created_at")
    before = len(client.get(BATCHES).json()["results"])
    if event.processed_at is None and before == 0:
        break  # the event is pending and no batch exists: a valid starting point
    print(f"attempt {attempt}: the beat tick landed before the check; trying a fresh harvest")
else:
    fail("could not observe the event pending before the drain (three attempts)")

print(
    f"harvest completed; event {event.id} pending; no residue batch yet; beat interval {INTERVAL}s"
)
started = time.monotonic()
while time.monotonic() - started < WINDOW:
    rows = client.get(BATCHES).json()["results"]
    if rows:
        event.refresh_from_db()
        if event.processed_at is None:
            fail("a batch exists but the event was never marked processed")
        waited = time.monotonic() - started
        print(
            f"AUTO-DRAIN PROOF OK: residue batch appeared {waited:.0f}s after the harvest "
            f"(beat interval {INTERVAL}s) with no manual drain; crop={rows[0]['crop']}"
        )
        sys.exit(0)
    time.sleep(1)
fail(f"no residue batch within {WINDOW:.0f}s; the beat did not drain the outbox")
