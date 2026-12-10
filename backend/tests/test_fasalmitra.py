"""Phase 4 gate: a harvest date change flags every dependent machinery and labour booking for
re-confirmation instead of silently rescheduling it. fasalmitra learns of confirmed orders from the
outbox (`order.confirmed`) and reaches khetisadhan only through `khetisadhan.services`.
"""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from django.contrib.gis.geos import Point

from coordination import dispatcher
from coordination.models import CoordinationEvent
from coordination.tasks import drain_outbox
from core.models import Farm
from khetisadhan.models import Booking, Resource, ResourceCategory
from kisanmandi import services as market

from .conftest import client_for
from .factories import FarmerProfileFactory, FPOFactory, MembershipFactory, UserFactory
from .test_kisanmandi import TXN, make_listing

PLANS = "/api/v1/plans/"
HARVEST = date.today() + timedelta(days=30)
NEW_HARVEST = HARVEST + timedelta(days=9)


def at(days, hour=6):
    base = datetime.now(UTC) + timedelta(days=days)
    return base.replace(hour=hour, minute=0, second=0, microsecond=0)


def resource_of(category, owner_role="machinery_provider"):
    return Resource.objects.create(
        owner=UserFactory(role_code=owner_role),
        category=ResourceCategory.objects.get(code=category),
        name=f"demo {category}",
        location=Point(73.79, 19.99, srid=4326),
        rate=Decimal("500.00"),
        rate_unit="hour",
    )


def booking_for(resource, requester, status=Booking.CONFIRMED, days=30):
    return Booking.objects.create(
        resource=resource, requester=requester, starts_at=at(days), ends_at=at(days, 14),
        status=status, exclusive=True,
    )  # fmt: skip


def make_plan(farmer):
    res = client_for(farmer.user).post(
        PLANS,
        {"crop": "onion", "harvest_date": HARVEST.isoformat(), "name": "Rabi onion"},
        format="json",
    )
    assert res.status_code == 201, res.content
    return res.json()


def attach(client, plan_id, booking, purpose="harvest"):
    res = client.post(
        f"{PLANS}{plan_id}/bookings/",
        {"booking_id": str(booking.pk), "purpose": purpose},
        format="json",
    )
    assert res.status_code == 201, res.content
    return res.json()


# ---- THE GATE ------------------------------------------------------------------------------


@TXN
def test_harvest_date_change_flags_dependent_bookings_and_never_reschedules_them():
    farmer = FarmerProfileFactory()
    fc = client_for(farmer.user)
    plan = make_plan(farmer)
    harvester = booking_for(resource_of("harvester"), farmer.user)
    crew = booking_for(resource_of("harvest_labour", "labour_provider"), farmer.user)
    pending = booking_for(resource_of("tractor"), farmer.user, Booking.REQUESTED)
    cancelled = booking_for(resource_of("sprayer"), farmer.user, Booking.CANCELLED)
    for b in (harvester, crew, pending, cancelled):
        attach(fc, plan["id"], b)
    before = {
        b.pk: (b.status, b.starts_at, b.ends_at) for b in (harvester, crew, pending, cancelled)
    }

    res = fc.post(
        f"{PLANS}{plan['id']}/change-harvest-date/",
        {"harvest_date": NEW_HARVEST.isoformat(), "reason": "rain delay"},
        format="json",
    )
    assert res.status_code == 200, res.content
    body = res.json()
    assert body["harvest_date"] == NEW_HARVEST.isoformat()
    assert {x["booking_id"] for x in body["flagged"]} == {
        str(harvester.pk),
        str(crew.pk),
        str(pending.pk),
    }

    for b in (harvester, crew, pending, cancelled):
        b.refresh_from_db()
        assert (b.status, b.starts_at, b.ends_at) == before[b.pk]  # never silently rescheduled
    for b in (harvester, crew, pending):
        assert b.needs_reconfirmation is True and b.reconfirmation_reason == "harvest_date_changed"
    assert cancelled.needs_reconfirmation is False  # a dead booking is not resurrected as a task
    assert CoordinationEvent.objects.filter(event_type="harvest.date_changed").count() == 1
    assert CoordinationEvent.objects.filter(event_type="booking.needs_reconfirmation").count() == 3

    # the provider sees it and decides; until then a flagged booking cannot be completed
    owner = client_for(harvester.resource.owner)
    seen = owner.get(f"/api/v1/equipment/bookings/{harvester.pk}/").json()
    assert seen["needs_reconfirmation"] is True and "reconfirm" in seen["transitions"]
    blocked = owner.post(f"/api/v1/equipment/bookings/{harvester.pk}/complete/")
    assert blocked.status_code == 409 and blocked.json()["code"] == "booking_needs_reconfirmation"
    ok = owner.post(f"/api/v1/equipment/bookings/{harvester.pk}/reconfirm/")
    assert ok.status_code == 200 and ok.json()["needs_reconfirmation"] is False
    # the farmer's plan view shows live state of each dependent booking
    view = fc.get(f"{PLANS}{plan['id']}/").json()
    states = {x["booking_id"]: x["needs_reconfirmation"] for x in view["bookings"]}
    assert states[str(harvester.pk)] is False and states[str(crew.pk)] is True


@TXN
def test_an_unchanged_date_flags_nothing_and_harvest_date_is_only_changed_by_the_action():
    farmer = FarmerProfileFactory()
    fc = client_for(farmer.user)
    plan = make_plan(farmer)
    b = booking_for(resource_of("harvester"), farmer.user)
    attach(fc, plan["id"], b)
    same = fc.post(
        f"{PLANS}{plan['id']}/change-harvest-date/",
        {"harvest_date": HARVEST.isoformat()},
        format="json",
    )
    assert same.status_code == 200 and same.json()["flagged"] == []
    b.refresh_from_db()
    assert b.needs_reconfirmation is False
    patch = fc.patch(
        f"{PLANS}{plan['id']}/", {"harvest_date": NEW_HARVEST.isoformat()}, format="json"
    )
    assert patch.status_code in (200, 400)
    assert fc.get(f"{PLANS}{plan['id']}/").json()["harvest_date"] == HARVEST.isoformat()


@TXN
def test_only_the_plan_owner_can_attach_their_own_bookings_and_change_dates():
    farmer, other = FarmerProfileFactory(), FarmerProfileFactory()
    plan = make_plan(farmer)
    theirs = booking_for(resource_of("harvester"), other.user)
    mine = booking_for(resource_of("harvester"), farmer.user)
    fc, oc = client_for(farmer.user), client_for(other.user)
    refused = fc.post(
        f"{PLANS}{plan['id']}/bookings/", {"booking_id": str(theirs.pk)}, format="json"
    )
    assert refused.status_code in (400, 403, 404)
    assert oc.get(f"{PLANS}{plan['id']}/").status_code == 404
    assert (
        oc.post(
            f"{PLANS}{plan['id']}/change-harvest-date/",
            {"harvest_date": NEW_HARVEST.isoformat()},
            format="json",
        ).status_code
        == 404
    )
    assert client_for(UserFactory(role_code="agri_buyer")).get(PLANS).status_code == 403
    attach(fc, plan["id"], mine)
    assert (
        fc.post(
            f"{PLANS}{plan['id']}/bookings/", {"booking_id": str(mine.pk)}, format="json"
        ).status_code
        == 409
    )  # already attached


# ---- consuming order.confirmed -----------------------------------------------------------------


@TXN
def test_confirmed_order_reaches_fasalmitra_by_outbox_and_machinery_comes_from_khetisadhan():
    from fasalmitra import handlers

    dispatcher.clear_handlers()
    handlers.register()
    farmer = FarmerProfileFactory()
    farm = Farm.objects.create(
        owner=farmer, name="North plot", location=Point(73.79, 19.99, srid=4326)
    )
    listing = make_listing(farmer, quantity="100", crop="onion")
    listing.farm, listing.harvest_date = farm, HARVEST
    listing.save()
    resource_of("harvester")
    order = market.place_order(UserFactory(role_code="agri_buyer"), listing.pk, Decimal("40"))
    market.transition(order.pk, "confirm", farmer.user)
    assert CoordinationEvent.objects.filter(event_type="order.confirmed").count() == 1

    assert drain_outbox() >= 1
    plans = client_for(farmer.user).get(PLANS).json()["results"]
    assert len(plans) == 1 and plans[0]["harvest_date"] == HARVEST.isoformat()
    plan = client_for(farmer.user).get(f"{PLANS}{plans[0]['id']}/").json()
    assert plan["commitments"][0]["order_id"] == str(order.pk)
    assert (
        plan["commitments"][0]["quantity"] == "40.000"
        and plan["commitments"][0]["unit"] == "quintal"
    )
    assert [m["category"] for m in plan["suggested_machinery"]] == ["harvester"]
    drain_outbox()  # replaying changes nothing
    assert len(client_for(farmer.user).get(PLANS).json()["results"]) == 1
    assert len(client_for(farmer.user).get(f"{PLANS}{plans[0]['id']}/").json()["commitments"]) == 1


# ---- attendance: workers present on a date, against a labour booking ---------------------------


def crew_booking(farmer, heads="10", days=30):
    from core.models import Unit

    crew = Resource.objects.create(
        owner=UserFactory(role_code="labour_provider"),
        category=ResourceCategory.objects.get(code="harvest_labour"),
        name="Harvest crew", location=Point(73.79, 19.99, srid=4326), rate=Decimal("400.00"),
        rate_unit="head_day", capacity_quantity=Decimal("15"),
        capacity_unit=Unit.objects.get(code="head"),
    )  # fmt: skip
    return Booking.objects.create(
        resource=crew, requester=farmer.user, starts_at=at(days), ends_at=at(days + 2),
        status=Booking.CONFIRMED, exclusive=False, quantity=Decimal(heads),
    )  # fmt: skip


def attend(client, plan_id, booking, day, present, note=""):
    return client.post(
        f"{PLANS}{plan_id}/attendance/",
        {"booking_id": str(booking.pk), "work_date": day.isoformat(), "workers_present": present,
         "note": note},
        format="json",
    )  # fmt: skip


@TXN
def test_attendance_is_recorded_per_date_corrected_in_place_and_totalled_in_person_days():
    farmer = FarmerProfileFactory()
    fc = client_for(farmer.user)
    plan = make_plan(farmer)
    crew = crew_booking(farmer, heads="10")
    attach(fc, plan["id"], crew, "harvest")
    d1, d2 = crew.starts_at.date(), crew.starts_at.date() + timedelta(days=1)
    assert attend(fc, plan["id"], crew, d1, 8).status_code == 201
    assert attend(fc, plan["id"], crew, d2, 10).status_code == 201
    again = attend(fc, plan["id"], crew, d1, 9)  # correcting a day replaces it, no duplicate
    assert again.status_code == 200
    rows = fc.get(f"{PLANS}{plan['id']}/attendance/").json()
    assert sorted((r["work_date"], r["workers_present"]) for r in rows) == [
        (d1.isoformat(), 9), (d2.isoformat(), 10)
    ]  # fmt: skip
    view = fc.get(f"{PLANS}{plan['id']}/").json()["bookings"][0]
    assert view["heads_booked"] == "10.000" and view["person_days"] == 19


@TXN
def test_attendance_rules_heads_dates_labour_only_and_who_may_record():
    farmer, other = FarmerProfileFactory(), FarmerProfileFactory()
    fc, oc = client_for(farmer.user), client_for(other.user)
    plan = make_plan(farmer)
    crew = crew_booking(farmer, heads="10")
    machine = booking_for(resource_of("harvester"), farmer.user)
    attach(fc, plan["id"], crew)
    attach(fc, plan["id"], machine)
    day = crew.starts_at.date()
    too_many = attend(fc, plan["id"], crew, day, 11)
    assert too_many.status_code == 400 and too_many.json()["code"] == "more_than_booked"
    outside = attend(fc, plan["id"], crew, day + timedelta(days=9), 5)
    assert outside.status_code == 400 and outside.json()["code"] == "outside_booking"
    assert attend(fc, plan["id"], machine, day, 1).status_code == 400  # machinery has no headcount
    assert attend(oc, plan["id"], crew, day, 5).status_code == 404  # another farmer
    # an FPO coordinator may record only with live manage consent over this farmer
    fpo_user = UserFactory(role_code="fpo")
    fpo = FPOFactory(admin=fpo_user)
    now = datetime.now(UTC)
    membership = MembershipFactory(
        fpo=fpo, farmer=farmer, consent_granted=True, consent_granted_at=now, scope="read"
    )
    assert (
        attend(client_for(fpo_user), plan["id"], crew, day, 5).status_code == 404
    )  # read is not enough
    membership.scope = "manage"
    membership.save()
    done = attend(client_for(fpo_user), plan["id"], crew, day, 5)
    assert done.status_code == 201, done.content
    membership.consent_granted = False
    membership.save()
    assert attend(client_for(fpo_user), plan["id"], crew, day, 6).status_code == 404  # revoked
