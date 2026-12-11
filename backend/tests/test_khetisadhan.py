"""Phase 3 gate: two confirmed bookings on one resource over an overlapping interval are refused
by the DATABASE (EXCLUDE USING gist, needs btree_gist), and the API answers 409 naming the window.

The EXCLUDE needs the btree_gist extension. On the Windows shim that extension cannot load, so the
raw-database test skips there (reason printed); run it under Docker (docs/VERIFY_ON_DOCKER.md).
Everything else here (service lock, API 409, concurrency, capacity) runs on the shim.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from django.contrib.gis.geos import Point
from django.db import IntegrityError, connection, transaction

from core.models import Unit
from khetisadhan import services
from khetisadhan.models import AvailabilityWindow, Booking, Resource, ResourceCategory
from khetisadhan.services import iso

from .conftest import client_for, skip_unless
from .factories import FarmerProfileFactory, UserFactory
from .test_kisanmandi import TXN, run_parallel

# Relative to now: the service refuses bookings in the past, so fixed dates would rot.
BASE = (datetime.now(UTC) + timedelta(days=10)).replace(hour=6, minute=0, second=0, microsecond=0)


def at(hours):
    return BASE + timedelta(hours=hours)


def provider():
    return UserFactory(role_code="machinery_provider")


def make_resource(owner=None, category="tractor", **kw):
    kw.setdefault("name", "Mahindra 575")
    return Resource.objects.create(
        owner=owner or provider(),
        category=ResourceCategory.objects.get(code=category),
        location=Point(73.79, 19.99, srid=4326),
        rate=Decimal("600.00"),
        rate_unit="hour",
        **kw,
    )


def make_storage(capacity="100"):
    return make_resource(
        category="cold_storage",
        name="Nashik cold room",
        capacity_quantity=Decimal(capacity),
        capacity_unit=Unit.objects.get(code="quintal"),
    )


def booking(resource, start, end, status=Booking.REQUESTED, requester=None, **kw):
    return Booking.objects.create(
        resource=resource,
        requester=requester or FarmerProfileFactory().user,
        starts_at=at(start),
        ends_at=at(end),
        status=status,
        **kw,
    )


def _has_exclusion_constraint():
    with connection.cursor() as cur:
        cur.execute(
            "SELECT 1 FROM pg_constraint WHERE conname = 'booking_no_overlap_when_confirmed'"
        )
        return cur.fetchone() is not None


# ---- THE GATE ------------------------------------------------------------------------------


@TXN
def test_database_refuses_two_confirmed_bookings_over_one_interval():
    skip_unless(_has_exclusion_constraint(), "EXCLUDE needs btree_gist (real PostGIS image only)")
    r = make_resource()
    booking(r, 0, 4, Booking.CONFIRMED)
    with pytest.raises(IntegrityError), transaction.atomic():
        booking(r, 2, 6, Booking.CONFIRMED)  # raw ORM: bypasses every service check
    booking(r, 4, 8, Booking.CONFIRMED)  # touching is fine: ranges are [start, end)
    booking(r, 1, 3, Booking.REQUESTED)  # only *confirmed* rows are exclusive
    other = make_resource()
    booking(other, 2, 6, Booking.CONFIRMED)  # a different resource is unaffected


def _copy_booking_sql(shift_days=0):
    """INSERT ... SELECT cloning a booking row with a new id and an optionally shifted interval.
    Plain SQL: no ORM, no model save(), no service code between the statement and the database."""
    cols = [f.column for f in Booking._meta.concrete_fields]
    shifted = {"starts_at", "ends_at"}
    select = ", ".join(
        "gen_random_uuid()"
        if c == "id"
        else (f"{c} + interval '{shift_days} days'" if c in shifted else c)
        for c in cols
    )
    return (
        f"INSERT INTO khetisadhan_booking ({', '.join(cols)}) SELECT {select} "
        "FROM khetisadhan_booking WHERE id = %s"
    )


@TXN
def test_raw_sql_insert_of_an_overlapping_confirmed_exclusive_booking_is_rejected_by_postgres():
    skip_unless(_has_exclusion_constraint(), "EXCLUDE needs btree_gist (real PostGIS image only)")
    r = make_resource()
    first = booking(r, 0, 4, Booking.CONFIRMED)
    assert first.exclusive is True  # machinery: the exclusive flag is set by the service default
    with pytest.raises(IntegrityError) as err, transaction.atomic(), connection.cursor() as c:
        c.execute(_copy_booking_sql(0), [first.pk])  # same resource, same interval
    assert "booking_no_overlap_when_confirmed" in str(err.value)
    print("RAW INSERT REJECTED BY DATABASE:", str(err.value).splitlines()[0])
    with connection.cursor() as c:  # control: the same statement with a later interval is accepted
        c.execute(_copy_booking_sql(30), [first.pk])
    assert Booking.objects.filter(resource=r, status=Booking.CONFIRMED).count() == 2


@TXN
def test_api_returns_409_naming_the_conflicting_window():
    r = make_resource()
    owner = client_for(r.owner)
    first = booking(r, 0, 4)
    second = booking(r, 2, 6)
    assert owner.post(f"/api/v1/equipment/bookings/{first.pk}/approve/").status_code == 200
    res = owner.post(f"/api/v1/equipment/bookings/{second.pk}/approve/")
    assert res.status_code == 409, res.content
    body = res.json()
    assert body["code"] == "booking_conflict"
    assert body["params"]["starts_at"] == first.starts_at.isoformat().replace("+00:00", "Z")
    assert body["params"]["ends_at"] == first.ends_at.isoformat().replace("+00:00", "Z")
    assert (
        f"{first.starts_at:%Y-%m-%d %H:%M}" in body["detail"]
    )  # the window is named in the message too
    second.refresh_from_db()
    assert second.status == Booking.REQUESTED  # nothing half-applied


@TXN
def test_concurrent_approvals_over_one_interval_confirm_exactly_one():
    r = make_resource()
    rows = [booking(r, 0, 4), booking(r, 1, 5), booking(r, 3, 7)]
    out = run_parallel([lambda b=b: services.approve_booking(b.pk, r.owner) for b in rows])
    assert [o[0] for o in out].count("ok") == 1, out
    assert all(isinstance(o[1], services.BookingConflict) for o in out if o[0] == "err")
    assert Booking.objects.filter(resource=r, status=Booking.CONFIRMED).count() == 1


# ---- catalogue, availability, request flow --------------------------------------------------


@pytest.mark.django_db
def test_catalogue_lists_categories_and_provider_creates_a_resource():
    owner = provider()
    c = client_for(owner)
    cats = c.get("/api/v1/equipment/categories/").json()
    assert {"tractor", "harvester", "cold_storage"} <= {x["code"] for x in cats}
    r = c.post(
        "/api/v1/equipment/resources/",
        {
            "category": "tractor", "name": "Sonalika 60", "rate": "550.00", "rate_unit": "hour",
            "location": {"type": "Point", "coordinates": [73.8, 20.0]},
        },
        format="json",
    )  # fmt: skip
    assert r.status_code == 201, r.content
    assert r.json()["owner_name"] == owner.name
    farmer = client_for(FarmerProfileFactory().user)
    assert farmer.post("/api/v1/equipment/resources/", {}, format="json").status_code == 403


@pytest.mark.django_db
def test_only_the_owner_edits_a_resource_and_everyone_sees_active_ones():
    r = make_resource()
    other = client_for(provider())
    assert other.patch(
        f"/api/v1/equipment/resources/{r.pk}/", {"name": "x"}, format="json"
    ).status_code in (403, 404)
    farmer = client_for(FarmerProfileFactory().user)
    assert farmer.get(f"/api/v1/equipment/resources/{r.pk}/").status_code == 200
    Resource.objects.filter(pk=r.pk).update(is_active=False)
    assert farmer.get(f"/api/v1/equipment/resources/{r.pk}/").status_code == 404


@TXN
def test_request_flow_and_provider_decides():
    r = make_resource()
    fc = client_for(FarmerProfileFactory().user)
    res = fc.post(
        "/api/v1/equipment/bookings/",
        {
            "resource": str(r.pk),
            "starts_at": at(0).isoformat(),
            "ends_at": at(4).isoformat(),
            "note": "harvest",
        },
        format="json",
    )
    assert res.status_code == 201, res.content
    b = res.json()
    assert b["status"] == "requested" and b["total_price"] == "2400.00"  # 4h x 600
    assert (
        fc.post(f"/api/v1/equipment/bookings/{b['id']}/approve/").status_code == 403
    )  # requester can't
    assert client_for(provider()).post(
        f"/api/v1/equipment/bookings/{b['id']}/approve/"
    ).status_code in (403, 404)
    assert (
        client_for(r.owner).post(f"/api/v1/equipment/bookings/{b['id']}/approve/").status_code
        == 200
    )
    assert fc.post(f"/api/v1/equipment/bookings/{b['id']}/cancel/").status_code == 200
    assert fc.post(f"/api/v1/equipment/bookings/{b['id']}/cancel/").status_code == 409
    # status is never writable
    assert fc.patch(
        f"/api/v1/equipment/bookings/{b['id']}/", {"status": "completed"}, format="json"
    ).status_code in (404, 405)


@TXN
def test_request_over_a_confirmed_window_is_refused_up_front_with_409():
    r = make_resource()
    booking(r, 0, 4, Booking.CONFIRMED)
    fc = client_for(FarmerProfileFactory().user)
    res = fc.post(
        "/api/v1/equipment/bookings/",
        {"resource": str(r.pk), "starts_at": at(3).isoformat(), "ends_at": at(5).isoformat()},
        format="json",
    )
    assert res.status_code == 409 and res.json()["code"] == "booking_conflict"


@TXN
def test_booking_must_sit_inside_an_availability_window_when_windows_exist():
    r = make_resource()
    fc = client_for(FarmerProfileFactory().user)
    ask = lambda s, e: fc.post(  # noqa: E731
        "/api/v1/equipment/bookings/",
        {"resource": str(r.pk), "starts_at": at(s).isoformat(), "ends_at": at(e).isoformat()},
        format="json",
    )
    assert ask(0, 2).status_code == 201  # no windows yet: always available
    owner = client_for(r.owner)
    w = owner.post(
        f"/api/v1/equipment/resources/{r.pk}/availability/",
        {"starts_at": at(24).isoformat(), "ends_at": at(48).isoformat()},
        format="json",
    )
    assert w.status_code == 201, w.content
    bad = ask(0, 2)
    assert bad.status_code == 400 and bad.json()["code"] == "outside_availability"
    assert ask(26, 30).status_code == 201
    assert client_for(provider()).post(
        f"/api/v1/equipment/resources/{r.pk}/availability/",
        {"starts_at": at(1).isoformat(), "ends_at": at(2).isoformat()}, format="json",
    ).status_code in (403, 404)  # fmt: skip
    assert AvailabilityWindow.objects.filter(resource=r).count() == 1


@pytest.mark.django_db
def test_end_must_be_after_start():
    r = make_resource()
    fc = client_for(FarmerProfileFactory().user)
    res = fc.post(
        "/api/v1/equipment/bookings/",
        {"resource": str(r.pk), "starts_at": at(4).isoformat(), "ends_at": at(4).isoformat()},
        format="json",
    )
    assert res.status_code == 400


# ---- storage capacity ----------------------------------------------------------------------


@TXN
def test_storage_bookings_may_overlap_but_never_beyond_capacity():
    s = make_storage("100")
    fc = client_for(FarmerProfileFactory().user)
    owner = client_for(s.owner)

    def ask(qty, a=0, b=48):
        return fc.post(
            "/api/v1/equipment/bookings/",
            {
                "resource": str(s.pk),
                "starts_at": at(a).isoformat(),
                "ends_at": at(b).isoformat(),
                "quantity": qty,
            },
            format="json",
        )

    first, second, third = ask("60"), ask("30"), ask("20")
    assert {first.status_code, second.status_code, third.status_code} == {201}
    ok = lambda r: owner.post(f"/api/v1/equipment/bookings/{r.json()['id']}/approve/")  # noqa: E731
    assert ok(first).status_code == 200  # 60/100
    assert ok(second).status_code == 200  # 90/100 (overlapping storage bookings are allowed)
    over = ok(third)  # 110/100
    assert over.status_code == 409 and over.json()["code"] == "storage_capacity_exceeded"
    assert over.json()["params"]["free"] == "10.000"
    assert ask("5", a=100, b=120).status_code == 201  # a later window has room


@TXN
def test_concurrent_storage_approvals_never_exceed_capacity():
    s = make_storage("100")
    rows = [booking(s, 0, 24, quantity=Decimal("40"), exclusive=False) for _ in range(4)]
    out = run_parallel([lambda b=b: services.approve_booking(b.pk, s.owner) for b in rows])
    assert [o[0] for o in out].count("ok") == 2, out  # 40 + 40 fits, a third would be 120
    confirmed = Booking.objects.filter(resource=s, status=Booking.CONFIRMED)
    assert sum(b.quantity for b in confirmed) <= Decimal("100")


# ---- search ----------------------------------------------------------------------------------


@pytest.mark.django_db
def test_search_filters_by_category_and_free_window_without_a_location():
    tractor = make_resource()
    make_resource(category="harvester", name="Combine")
    booking(tractor, 0, 4, Booking.CONFIRMED)
    fc = client_for(FarmerProfileFactory().user)

    def names(q):
        return {x["name"] for x in fc.get(f"/api/v1/equipment/resources/?{q}").json()["results"]}

    assert names("category=harvester") == {"Combine"}
    start, end = at(1).isoformat().replace("+00:00", "Z"), at(3).isoformat().replace("+00:00", "Z")
    assert names(f"free_from={start}&free_to={end}") == {"Combine"}  # tractor is taken then


def _has_postgis():
    with connection.cursor() as cur:
        cur.execute("SELECT to_regclass('spatial_ref_sys') IS NOT NULL")
        return cur.fetchone()[0]


@pytest.mark.django_db
def test_geographic_search_orders_by_distance_and_applies_the_radius():
    skip_unless(_has_postgis(), "needs real PostGIS (ST_DWithin / ST_Distance)")
    near = make_resource(name="Near")
    far = make_resource(name="Far")
    Resource.objects.filter(pk=far.pk).update(location=Point(77.2, 28.6, srid=4326))  # Delhi
    fc = client_for(FarmerProfileFactory().user)
    rows = fc.get("/api/v1/equipment/resources/?lat=20.0&lng=73.8&radius_km=50").json()["results"]
    assert [x["name"] for x in rows] == ["Near"]
    assert 0 <= rows[0]["distance_km"] < 5
    assert near.pk


# ---- retry safety (standing rule: every mutation takes an idempotency key) -------------------


@TXN
def test_a_retried_booking_request_with_the_same_key_creates_one_booking():
    r = make_resource()
    fc = client_for(FarmerProfileFactory().user)
    body = {"resource": str(r.pk), "starts_at": at(0).isoformat(), "ends_at": at(2).isoformat()}
    first = fc.post(
        "/api/v1/equipment/bookings/", body, format="json", headers={"Idempotency-Key": "k-1"}
    )
    again = fc.post(
        "/api/v1/equipment/bookings/", body, format="json", headers={"Idempotency-Key": "k-1"}
    )
    assert first.status_code == again.status_code == 201
    assert again.json()["id"] == first.json()["id"] and again["Idempotent-Replay"] == "true"
    assert Booking.objects.filter(resource=r).count() == 1
    other = fc.post(
        "/api/v1/equipment/bookings/", body, format="json", headers={"Idempotency-Key": "k-2"}
    )
    assert other.status_code == 201 and Booking.objects.filter(resource=r).count() == 2


@TXN
def test_concurrent_retries_with_one_key_do_the_work_once():
    r = make_resource()
    user = FarmerProfileFactory().user
    body = {"resource": str(r.pk), "starts_at": at(0).isoformat(), "ends_at": at(2).isoformat()}

    def send():
        return client_for(user).post(
            "/api/v1/equipment/bookings/", body, format="json", headers={"Idempotency-Key": "same"}
        )

    out = run_parallel([send, send, send])
    assert all(o[0] == "ok" and o[1].status_code == 201 for o in out), out
    assert Booking.objects.filter(resource=r).count() == 1


@TXN
def test_an_error_is_not_stored_so_a_corrected_retry_with_the_key_works():
    r = make_resource()
    booking(r, 0, 4, Booking.CONFIRMED)
    fc = client_for(FarmerProfileFactory().user)
    h = {"Idempotency-Key": "fix-me"}
    clash = {"resource": str(r.pk), "starts_at": at(1).isoformat(), "ends_at": at(2).isoformat()}
    assert (
        fc.post("/api/v1/equipment/bookings/", clash, format="json", headers=h).status_code == 409
    )
    ok = {"resource": str(r.pk), "starts_at": at(5).isoformat(), "ends_at": at(6).isoformat()}
    assert fc.post("/api/v1/equipment/bookings/", ok, format="json", headers=h).status_code == 201


# ---- the `exclusive` flag is service-set only; capacity N refuses the N+1th ---------------------


@TXN
def test_a_client_cannot_set_exclusive_or_status_through_any_endpoint():
    r = make_resource()  # machinery
    s = make_storage("100")
    fc = client_for(FarmerProfileFactory().user)
    sent = {"exclusive": False, "total_price": "1.00"}
    body = {
        "resource": str(r.pk),
        "starts_at": at(0).isoformat(),
        "ends_at": at(2).isoformat(),
        **sent,
    }
    res = fc.post("/api/v1/equipment/bookings/", body, format="json")
    assert res.status_code == 201, res.content
    assert Booking.objects.get(pk=res.json()["id"]).exclusive is True  # machinery stays exclusive
    assert Booking.objects.get(pk=res.json()["id"]).total_price == Decimal("1200.00")  # 2h x 600
    assert "exclusive" not in res.json()
    # the other direction: storage cannot be made exclusive; status is refused on create
    body = {"resource": str(s.pk), "starts_at": at(0).isoformat(), "ends_at": at(9).isoformat(),
            "quantity": "10", "exclusive": True}  # fmt: skip
    res = fc.post("/api/v1/equipment/bookings/", body, format="json")
    assert Booking.objects.get(pk=res.json()["id"]).exclusive is False
    assert (
        fc.post(
            "/api/v1/equipment/bookings/", {**body, "status": "confirmed"}, format="json"
        ).status_code
        == 400
    )
    owner = client_for(r.owner)
    assert (
        owner.patch(
            f"/api/v1/equipment/resources/{r.pk}/", {"exclusive": False}, format="json"
        ).status_code
        == 200
    )
    assert not hasattr(Resource, "exclusive")


@TXN
def test_storage_of_capacity_n_refuses_the_next_overlapping_booking_naming_capacity_and_window():
    s = make_storage("100")
    rows = [booking(s, 0, 24, quantity=Decimal("50"), exclusive=False) for _ in range(3)]
    owner = client_for(s.owner)
    assert owner.post(f"/api/v1/equipment/bookings/{rows[0].pk}/approve/").status_code == 200
    assert (
        owner.post(f"/api/v1/equipment/bookings/{rows[1].pk}/approve/").status_code == 200
    )  # 100/100
    res = owner.post(f"/api/v1/equipment/bookings/{rows[2].pk}/approve/")
    assert res.status_code == 409
    body = res.json()
    assert body["code"] == "storage_capacity_exceeded"
    assert body["params"]["capacity"] == "100.000" and body["params"]["free"] == "0.000"
    assert body["params"]["starts_at"] == iso(rows[2].starts_at) and body["params"][
        "ends_at"
    ] == iso(rows[2].ends_at)
    assert "100.000" in body["detail"] and f"{rows[2].starts_at:%Y-%m-%d %H:%M}" in body["detail"]
    rows[2].refresh_from_db()
    assert rows[2].status == Booking.REQUESTED


# ---- labour crews reuse the storage rule: crew size is capacity, bookings ask for heads --------


def make_crew(size="15"):
    return Resource.objects.create(
        owner=UserFactory(role_code="labour_provider"),
        category=ResourceCategory.objects.get(code="harvest_labour"),
        name="Harvest crew",
        location=Point(73.79, 19.99, srid=4326),
        rate=Decimal("400.00"),
        rate_unit="head_day",
        capacity_quantity=Decimal(size),
        capacity_unit=Unit.objects.get(code="head"),
    )


@TXN
def test_a_crew_of_15_refuses_the_16th_head_and_prices_per_head_per_day():
    crew = make_crew("15")
    fc = client_for(FarmerProfileFactory().user)
    owner = client_for(crew.owner)

    def ask(heads, a=0, b=24):
        return fc.post(
            "/api/v1/equipment/bookings/",
            {"resource": str(crew.pk), "starts_at": at(a).isoformat(), "ends_at": at(b).isoformat(),
             "quantity": heads},
            format="json",
        )  # fmt: skip

    ten, five, one = ask("10"), ask("5"), ask("1")
    assert (
        ten.status_code == 201 and ten.json()["total_price"] == "4000.00"
    )  # 400 x 10 heads x 1 day
    assert ten.json()["unit"] == "head"
    assert owner.post(f"/api/v1/equipment/bookings/{ten.json()['id']}/approve/").status_code == 200
    assert (
        owner.post(f"/api/v1/equipment/bookings/{five.json()['id']}/approve/").status_code == 200
    )  # 15/15
    over = owner.post(f"/api/v1/equipment/bookings/{one.json()['id']}/approve/")
    assert over.status_code == 409 and over.json()["code"] == "storage_capacity_exceeded"
    assert (
        over.json()["params"]["capacity"] == "15.000" and over.json()["params"]["free"] == "0.000"
    )
    assert ask("16").status_code == 400  # more than the whole crew
    assert Booking.objects.get(pk=ten.json()["id"]).exclusive is False


@TXN
def test_concurrent_crew_approvals_never_exceed_the_crew():
    crew = make_crew("15")
    rows = [booking(crew, 0, 24, quantity=Decimal("6"), exclusive=False) for _ in range(4)]
    out = run_parallel([lambda b=b: services.approve_booking(b.pk, crew.owner) for b in rows])
    assert [o[0] for o in out].count("ok") == 2, out  # 6 + 6 fits; a third would be 18 > 15
    confirmed = Booking.objects.filter(resource=crew, status=Booking.CONFIRMED)
    assert sum(b.quantity for b in confirmed) <= Decimal("15")


@pytest.mark.django_db
def test_crew_needs_capacity_and_per_head_rate_and_machinery_cannot_be_per_head():
    lp = client_for(UserFactory(role_code="labour_provider"))
    base = {
        "name": "Crew",
        "rate": "400.00",
        "location": {"type": "Point", "coordinates": [73.8, 20]},
    }
    no_cap = lp.post(
        "/api/v1/equipment/resources/",
        {**base, "category": "harvest_labour", "rate_unit": "head_day"},
        format="json",
    )
    assert no_cap.status_code == 400 and "capacity_quantity" in no_cap.json()
    wrong_rate = lp.post(
        "/api/v1/equipment/resources/",
        {
            **base,
            "category": "harvest_labour",
            "rate_unit": "hour",
            "capacity_quantity": "15",
            "capacity_unit": "head",
        },
        format="json",
    )
    assert wrong_rate.status_code == 400 and "rate_unit" in wrong_rate.json()
    ok = lp.post(
        "/api/v1/equipment/resources/",
        {
            **base,
            "category": "harvest_labour",
            "rate_unit": "head_day",
            "capacity_quantity": "15",
            "capacity_unit": "head",
        },
        format="json",
    )
    assert ok.status_code == 201, ok.content
    mp = client_for(provider())
    bad = mp.post(
        "/api/v1/equipment/resources/",
        {**base, "category": "tractor", "rate_unit": "head_day"},
        format="json",
    )
    assert bad.status_code == 400
    assert (
        mp.post(
            "/api/v1/equipment/resources/",
            {
                **base,
                "category": "harvest_labour",
                "rate_unit": "head_day",
                "capacity_quantity": "15",
                "capacity_unit": "head",
            },
            format="json",
        ).status_code
        == 400
    )
