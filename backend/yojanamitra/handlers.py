"""yojanamitra reacts to changes elsewhere by re-checking eligibility.

Editing a farm or a profile can open a scheme the farmer did not qualify for an hour ago. core
cannot call into a module (CLAUDE.md), so core emits `farmer.profile_updated` on the outbox and
this handler picks it up - the same route every other cross-module effect in the project takes.
"""

from coordination import dispatcher

from . import services

NAME = "yojanamitra.refresh_eligibility"
EVENT = "farmer.profile_updated"


def on_profile_updated(event) -> None:
    from core.models import FarmerProfile

    farmer = FarmerProfile.objects.filter(pk=event.payload.get("farmer_id")).first()
    if farmer is None:
        # The profile was deleted between the edit and the drain. Nothing to recompute.
        return
    services.refresh_eligibility(farmer)


def register() -> None:
    if not any(n == NAME for n, _ in dispatcher.handlers_for(EVENT)):
        dispatcher.register_handler(EVENT, NAME, on_profile_updated)
