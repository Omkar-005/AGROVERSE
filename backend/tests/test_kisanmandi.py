"""Phase 2: kisanmandi. Invariants 1 and 3 are attempted concurrently against PostgreSQL."""

import threading
from datetime import date
from decimal import Decimal

import pytest
from django.contrib.gis.geos import Point
from django.db import IntegrityError, connection, connections

from core.models import Unit
from kisanmandi import services
from kisanmandi.models import Crop, Listing, SaleLotContribution

from .conftest import client_for, point_json, skip_unless
from .factories import FarmerProfileFactory, MembershipFactory, UserFactory

TXN = pytest.mark.django_db(transaction=True, serialized_rollback=True)


def make_listing(farmer=None, quantity="10", status=Listing.OPEN, crop="wheat", price="20.00"):
    farmer = farmer or FarmerProfileFactory()
    return Listing.objects.create(
        farmer=farmer,
        crop=Crop.objects.get(code=crop),
        quantity=Decimal(quantity),
        unit=Unit.objects.get(code="quintal"),
        price_per_unit=Decimal(price),
        available_from=date(2026, 1, 1),
        location=Point(73.79, 19.99, srid=4326),
        status=status,
    )


def photo_file():
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (8, 8), (10, 120, 10)).save(buf, "JPEG")
    return SimpleUploadedFile("p.jpg", buf.getvalue(), content_type="image/jpeg")


def add_photo(client, listing_id):
    r = client.post(
        f"/api/v1/market/listings/{listing_id}/photos/", {"image": photo_file()}, format="multipart"
    )
    assert r.status_code == 201, r.content


def buyer():
    return UserFactory(role_code="agri_buyer")


def run_parallel(fns):
    """Run callables in threads released together. Returns list of ('ok', v) / ('err', exc)."""
    barrier = threading.Barrier(len(fns))
    out = [None] * len(fns)

    def wrap(i, fn):
        try:
            barrier.wait(timeout=10)
            out[i] = ("ok", fn())
        except Exception as exc:  # noqa: BLE001 - the test inspects the type
            out[i] = ("err", exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=wrap, args=(i, f)) for i, f in enumerate(fns)]
    [t.start() for t in threads]
    [t.join(30) for t in threads]
    return out


# ---- invariant 1: never committed beyond quantity --------------------------------------------


@TXN
def test_concurrent_confirms_never_oversell():
    listing = make_listing(quantity="10")
    farmer_user = listing.farmer.user
    orders = [services.place_order(buyer(), listing.pk, Decimal("4")) for _ in range(6)]

    results = run_parallel(
        [lambda o=o: services.transition(o.pk, "confirm", farmer_user) for o in orders]
    )

    ok = [r for r in results if r[0] == "ok"]
    errs = [r[1] for r in results if r[0] == "err"]
    assert len(ok) == 2, results  # 4 + 4 fits in 10; a third would be 12
    assert all(isinstance(e, services.MarketConflict) for e in errs), errs
    listing.refresh_from_db()
    assert listing.committed_quantity == Decimal("8.000")
    assert listing.available_quantity == Decimal("2.000")


@TXN
def test_db_check_refuses_overcommit_even_without_the_service():
    listing = make_listing(quantity="10")
    with pytest.raises(IntegrityError):
        Listing.objects.filter(pk=listing.pk).update(committed_quantity=Decimal("10.001"))


@TXN
def test_concurrent_raw_increments_hit_the_check_constraint():
    """Bypass services entirely: the CHECK alone must stop the sum exceeding quantity."""
    listing = make_listing(quantity="10")

    def bump():
        from django.db.models import F

        return Listing.objects.filter(pk=listing.pk).update(
            committed_quantity=F("committed_quantity") + Decimal("4")
        )

    results = run_parallel([bump] * 5)
    errs = [r[1] for r in results if r[0] == "err"]
    assert sum(1 for r in results if r[0] == "ok") == 2
    assert errs and all(isinstance(e, IntegrityError) for e in errs), errs
    listing.refresh_from_db()
    assert listing.committed_quantity <= listing.quantity


@TXN
def test_cancel_releases_quantity_then_it_can_be_sold_again():
    listing = make_listing(quantity="10")
    fu = listing.farmer.user
    b1, b2 = buyer(), buyer()
    o1 = services.place_order(b1, listing.pk, Decimal("10"))
    o2 = services.place_order(b2, listing.pk, Decimal("5"))  # both pending: nothing committed yet
    services.transition(o1.pk, "confirm", fu)
    with pytest.raises(services.MarketConflict):
        services.transition(o2.pk, "confirm", fu)
    services.transition(o1.pk, "cancel", b1)
    services.transition(o2.pk, "confirm", fu)
    listing.refresh_from_db()
    assert listing.committed_quantity == Decimal("5.000")


# ---- invariant 3: a listing is in at most one open sale lot -------------------------------------


def _fpo_with_manage(farmer):
    m = MembershipFactory(farmer=farmer)
    m.consent_granted = True
    m.scope = "manage"
    from django.utils import timezone

    m.consent_granted_at = timezone.now()
    m.save()
    return m.fpo


@TXN
def test_listing_cannot_be_in_two_open_lots_concurrently():
    farmer = FarmerProfileFactory()
    listing = make_listing(farmer=farmer, quantity="10")
    fpo = _fpo_with_manage(farmer)
    crop, unit = listing.crop, listing.unit
    lots = [services.create_lot(fpo, crop, unit, f"Lot {i}", "20.00") for i in range(4)]

    results = run_parallel(
        [
            lambda lot=lot: services.contribute_to_lot(lot.pk, listing.pk, Decimal("3"), fpo.admin)
            for lot in lots
        ]
    )
    assert sum(1 for r in results if r[0] == "ok") == 1, results
    assert all(isinstance(r[1], services.MarketConflict) for r in results if r[0] == "err")
    assert SaleLotContribution.objects.filter(listing=listing, lot_open=True).count() == 1


@TXN
def test_unique_partial_index_refuses_a_second_open_contribution_directly():
    farmer = FarmerProfileFactory()
    listing = make_listing(farmer=farmer)
    fpo = _fpo_with_manage(farmer)
    a = services.create_lot(fpo, listing.crop, listing.unit, "A", "20.00")
    b = services.create_lot(fpo, listing.crop, listing.unit, "B", "20.00")
    SaleLotContribution.objects.create(lot=a, listing=listing, quantity=Decimal("1"))
    with pytest.raises(IntegrityError):
        SaleLotContribution.objects.create(lot=b, listing=listing, quantity=Decimal("1"))


@TXN
def test_listing_can_join_a_new_lot_after_the_first_is_cancelled():
    farmer = FarmerProfileFactory()
    listing = make_listing(farmer=farmer)
    fpo = _fpo_with_manage(farmer)
    a = services.create_lot(fpo, listing.crop, listing.unit, "A", "20.00")
    b = services.create_lot(fpo, listing.crop, listing.unit, "B", "20.00")
    services.contribute_to_lot(a.pk, listing.pk, Decimal("2"), fpo.admin)
    services.close_lot(a.pk, fpo.admin, cancel=True)
    services.contribute_to_lot(b.pk, listing.pk, Decimal("2"), fpo.admin)


@TXN
def test_lot_contribution_requires_manage_consent():
    farmer = FarmerProfileFactory()
    listing = make_listing(farmer=farmer)
    fpo = _fpo_with_manage(farmer)
    m = fpo.memberships.get()
    m.scope = "read"
    m.save()
    lot = services.create_lot(fpo, listing.crop, listing.unit, "A", "20.00")
    with pytest.raises(services.MarketForbidden):
        services.contribute_to_lot(lot.pk, listing.pk, Decimal("1"), fpo.admin)


# ---- offers: strict alternation, enforced by the database too ---------------------------------


@pytest.mark.django_db
def test_offer_alternation_in_service_and_db():
    listing = make_listing(quantity="10")
    b = buyer()
    offer = services.open_offer(b, listing.pk, Decimal("5"), Decimal("18"))
    with pytest.raises(services.MarketConflict):
        services.counter_offer(offer.pk, b, Decimal("5"), Decimal("19"))  # buyer twice
    services.counter_offer(offer.pk, listing.farmer.user, Decimal("5"), Decimal("19"))
    from kisanmandi.models import OfferRevision

    with pytest.raises(IntegrityError):
        # a seller revision on an odd round violates the alternation CHECK
        OfferRevision.objects.create(
            offer=offer, round=3, by="seller",
            quantity=Decimal("5"), price_per_unit=Decimal("19"),
        )  # fmt: skip


@pytest.mark.django_db
def test_accepting_an_offer_creates_a_pending_order_at_the_agreed_price():
    listing = make_listing(quantity="10")
    b = buyer()
    offer = services.open_offer(b, listing.pk, Decimal("5"), Decimal("18"))
    order = services.accept_offer(offer.pk, listing.farmer.user)
    line = order.lines.get()
    assert line.price_per_unit == Decimal("18.00")
    assert order.status == "pending"


# ---- API: three-layer permissions and named actions ---------------------------------------------


@pytest.mark.django_db
def test_listing_create_publish_and_buyer_sees_only_open():
    farmer = FarmerProfileFactory()
    c = client_for(farmer.user)
    body = {
        "crop": "wheat", "quantity": "10.000", "unit": "quintal", "price_per_unit": "20.00",
        "available_from": "2026-01-01", "location": point_json(),
    }  # fmt: skip
    r = c.post("/api/v1/market/listings/", body, format="json")
    assert r.status_code == 201, r.content
    lid = r.json()["id"]
    assert r.json()["status"] == "draft"
    bc = client_for(buyer())
    assert bc.get(f"/api/v1/market/listings/{lid}/").status_code == 404
    add_photo(c, lid)
    assert c.post(f"/api/v1/market/listings/{lid}/publish/").status_code == 200
    assert bc.get(f"/api/v1/market/listings/{lid}/").status_code == 200


@pytest.mark.django_db
def test_listing_cannot_be_opened_without_a_photo():
    """D-12. Presence first: the same listing opens once a photo is added, so the 400 below is
    the photo rule and not some other failure."""
    listing = make_listing(status=Listing.DRAFT)
    c = client_for(listing.farmer.user)
    r = c.post(f"/api/v1/market/listings/{listing.pk}/publish/")
    assert r.status_code == 400, r.content
    assert r.json()["code"] == "listing_needs_photo"
    listing.refresh_from_db()
    assert listing.status == Listing.DRAFT
    add_photo(c, listing.pk)
    assert c.post(f"/api/v1/market/listings/{listing.pk}/publish/").status_code == 200
    listing.refresh_from_db()
    assert listing.status == Listing.OPEN


@pytest.mark.django_db
def test_seeded_demo_listings_all_have_a_photo():
    from django.core.management import call_command

    call_command("seed_demo")
    call_command("seed_market")
    demo = Listing.objects.filter(is_demo_data=True, status=Listing.OPEN)
    assert demo.count() >= 3, "the seed produced too few open listings to check"
    assert [str(x.pk) for x in demo if not x.photos.exists()] == []


@pytest.mark.django_db
def test_status_cannot_be_written_through_patch():
    listing = make_listing(status=Listing.DRAFT)
    c = client_for(listing.farmer.user)
    r = c.patch(f"/api/v1/market/listings/{listing.pk}/", {"status": "open"}, format="json")
    assert r.status_code == 400
    listing.refresh_from_db()
    assert listing.status == Listing.DRAFT


@pytest.mark.django_db
def test_other_farmer_cannot_see_or_edit_a_listing():
    listing = make_listing()
    other = client_for(FarmerProfileFactory().user)
    assert other.get(f"/api/v1/market/listings/{listing.pk}/").status_code == 404
    r = other.patch(f"/api/v1/market/listings/{listing.pk}/", {"description": "x"}, format="json")
    assert r.status_code == 404


@pytest.mark.django_db
def test_buyer_cannot_create_listing_and_farmer_cannot_place_order():
    assert (
        client_for(buyer()).post("/api/v1/market/listings/", {}, format="json").status_code == 403
    )
    listing = make_listing()
    r = client_for(listing.farmer.user).post(
        "/api/v1/market/orders/", {"listing": str(listing.pk), "quantity": "1"}, format="json"
    )
    assert r.status_code == 403


@pytest.mark.django_db
def test_order_flow_through_named_actions_and_wrong_party_is_refused():
    listing = make_listing(quantity="10")
    b = buyer()
    bc, fc = client_for(b), client_for(listing.farmer.user)
    r = bc.post(
        "/api/v1/market/orders/", {"listing": str(listing.pk), "quantity": "4"}, format="json"
    )
    assert r.status_code == 201, r.content
    oid = r.json()["id"]
    assert bc.post(f"/api/v1/market/orders/{oid}/confirm/").status_code == 403  # buyer can't
    assert fc.post(f"/api/v1/market/orders/{oid}/confirm/").status_code == 200
    assert fc.post(f"/api/v1/market/orders/{oid}/confirm/").status_code == 409  # already
    details = {"transporter": "Patil Transport", "vehicle_number": "MH15AB1234"}
    assert (
        fc.post(f"/api/v1/market/orders/{oid}/dispatch/", details, format="json").status_code == 200
    )
    # a stranger sees nothing
    assert client_for(buyer()).get(f"/api/v1/market/orders/{oid}/").status_code == 404
    # status is not writable
    assert bc.patch(f"/api/v1/market/orders/{oid}/", {"status": "completed"}).status_code in (
        404,
        405,
    )


@pytest.mark.django_db
def test_order_detail_lists_the_transitions_the_caller_may_take():
    listing = make_listing()
    b = buyer()
    r = client_for(b).post(
        "/api/v1/market/orders/", {"listing": str(listing.pk), "quantity": "1"}, format="json"
    )
    oid = r.json()["id"]
    buyer_view = client_for(b).get(f"/api/v1/market/orders/{oid}/").json()
    farmer_view = client_for(listing.farmer.user).get(f"/api/v1/market/orders/{oid}/").json()
    names = lambda v: {t["action"] if isinstance(t, dict) else t for t in v["transitions"]}  # noqa: E731
    assert "confirm" in names(farmer_view) and "confirm" not in names(buyer_view)
    assert "cancel" in names(buyer_view)


# ---- matching ------------------------------------------------------------------------------------


def _has_postgis():
    with connection.cursor() as cur:
        cur.execute("SELECT to_regclass('spatial_ref_sys') IS NOT NULL")
        return cur.fetchone()[0]


@pytest.mark.django_db
def test_matches_are_ranked_and_explained_with_translatable_keys():
    from kisanmandi.models import ProcurementRequirement

    skip_unless(_has_postgis(), "needs real PostGIS (ST_DWithin / ST_Distance)")
    near = make_listing(price="19.00")
    far = make_listing(price="19.00")
    Listing.objects.filter(pk=far.pk).update(location=Point(77.2, 28.6, srid=4326))  # Delhi
    req = ProcurementRequirement.objects.create(
        buyer=buyer(), crop=near.crop, quantity=Decimal("5"), unit=near.unit,
        max_price_per_unit=Decimal("25"), min_grade="C", needed_by=date(2026, 6, 1),
        location=Point(73.8, 20.0, srid=4326), radius_km=500,
    )  # fmt: skip
    results = services.match_listings(req)
    assert [r["listing"].pk for r in results][:1] == [near.pk]
    assert far.pk not in [r["listing"].pk for r in results]  # outside radius
    top = results[0]
    assert 0 <= top["score"] <= 100
    assert all({"key", "params", "text"} <= set(e) for e in top["explanations"])
    assert abs(sum(c["weight"] for c in top["components"]) - 1.0) < 1e-9


def test_connection_is_postgres():
    assert connection.vendor == "postgresql"


@pytest.mark.django_db
def test_offer_api_returns_the_unit_with_quantity_and_price():
    """A quantity without its unit is meaningless when buying grain by weight."""
    listing = make_listing(quantity="10")
    b = buyer()
    r = client_for(b).post(
        "/api/v1/market/offers/",
        {"listing": str(listing.pk), "quantity": "5.500", "price_per_unit": "18.00"},
        format="json",
    )
    assert r.status_code == 201, r.content
    assert r.json()["unit"] == "quintal"
    seller_view = client_for(listing.farmer.user).get("/api/v1/market/offers/").json()
    row = seller_view["results"][0]
    assert row["unit"] == "quintal"
    assert row["revisions"][0]["quantity"] == "5.500"
    assert row["revisions"][0]["price_per_unit"] == "18.00"


def _confirmed_order(quantity="5", price="20.00"):
    """Returns (order_id, buyer client, farmer client); total = quantity * price."""
    listing = make_listing(quantity="10", price=price)
    b = buyer()
    bc, fc = client_for(b), client_for(listing.farmer.user)
    oid = bc.post(
        "/api/v1/market/orders/", {"listing": str(listing.pk), "quantity": quantity}, format="json"
    ).json()["id"]
    assert fc.post(f"/api/v1/market/orders/{oid}/confirm/").status_code == 200
    return oid, bc, fc


@TXN
def test_instalments_are_accepted_until_the_total_then_refused_with_409():
    oid, bc, _ = _confirmed_order(quantity="5", price="20.00")  # total 100.00
    pay = lambda amt: bc.post(  # noqa: E731
        f"/api/v1/market/orders/{oid}/payments/",
        {"amount": amt, "method": "cash"},
        format="json",
    )
    assert pay("40.00").status_code == 201
    o = bc.get(f"/api/v1/market/orders/{oid}/").json()
    assert (o["amount_declared"], o["amount_remaining"]) == ("40.00", "60.00")
    assert pay("60.00").status_code == 201  # exactly the total is allowed
    o = bc.get(f"/api/v1/market/orders/{oid}/").json()
    assert (o["amount_declared"], o["amount_remaining"]) == ("100.00", "0.00")
    r = pay("0.01")
    assert r.status_code == 409, r.content
    assert "remaining: 0.00" in r.json()["detail"]
    body = r.json()  # machine-readable, so the UI can translate it
    assert body["code"] == "payment_exceeds_total"
    assert body["params"] == {"declared": "100.00", "remaining": "0.00"}
    assert len(bc.get(f"/api/v1/market/orders/{oid}/").json()["payments"]) == 2


@TXN
def test_concurrent_declarations_cannot_overshoot_the_total():
    oid, _, _ = _confirmed_order(quantity="5", price="20.00")  # total 100.00
    order = services.Order.objects.get(pk=oid)
    me = order.buyer
    results = run_parallel(
        [lambda: services.declare_payment(oid, me, "70.00", "cash") for _ in range(4)]
    )
    ok = [r for r in results if r[0] == "ok"]
    assert len(ok) == 1, results  # 70 + 70 > 100, so only one can ever land
    assert all(isinstance(r[1], services.MarketConflict) for r in results if r[0] == "err")
    order.refresh_from_db()  # the payable is created by the first declaration
    assert services.declared_total(order) == Decimal("70.00")


@TXN
def test_buyers_only_see_open_lots_that_have_contributions():
    listing = make_listing(quantity="10")
    fpo = _fpo_with_manage(listing.farmer)
    empty = services.create_lot(fpo, listing.crop, listing.unit, "Empty", "20.00")
    full = services.create_lot(fpo, listing.crop, listing.unit, "Full", "20.00")
    services.contribute_to_lot(full.pk, listing.pk, "4", fpo.admin)
    r = client_for(buyer()).get("/api/v1/market/lots/")
    ids = [row["id"] for row in r.json()["results"]]
    assert str(full.pk) in ids and str(empty.pk) not in ids


# ---- place names (buyers see a name, not coordinates) ------------------------------------------


@pytest.mark.django_db
def test_listing_stores_and_exposes_its_place_name():
    farmer = FarmerProfileFactory()
    c = client_for(farmer.user)
    body = {
        "crop": "wheat", "quantity": "10.000", "unit": "quintal", "price_per_unit": "20.00",
        "available_from": "2026-01-01", "location": point_json(),
        "location_name": "Sinnar, Sinnar Taluka, Nashik District",
    }  # fmt: skip
    r = c.post("/api/v1/market/listings/", body, format="json")
    assert r.status_code == 201, r.content
    assert r.json()["location_name"] == "Sinnar, Sinnar Taluka, Nashik District"
    lid = r.json()["id"]
    add_photo(c, lid)
    assert c.post(f"/api/v1/market/listings/{lid}/publish/").status_code == 200
    seen = client_for(buyer()).get(f"/api/v1/market/listings/{lid}/").json()
    assert seen["location_name"] == "Sinnar, Sinnar Taluka, Nashik District"


def test_short_name_picks_village_taluka_district_without_repeats():
    from kisanmandi.placenames import short_name

    addr = {
        "village": "Pangri", "county": "Sinnar Taluka", "state_district": "Nashik District",
        "state": "Maharashtra", "postcode": "422103", "country": "India",
    }  # fmt: skip
    assert short_name(addr) == "Pangri, Sinnar Taluka, Nashik District"
    assert short_name({"city": "Nashik", "state_district": "Nashik"}) == "Nashik"
    assert short_name({"country": "India"}) == ""  # nothing usable: empty, never the country


@pytest.mark.django_db
def test_backfill_names_unnamed_listings_only(monkeypatch):
    from django.core.management import call_command

    named = make_listing()
    named.location_name = "Already, Named"
    named.save()
    blank = make_listing()
    calls = []
    monkeypatch.setattr(
        "kisanmandi.management.commands.name_listing_locations.reverse_name",
        lambda lat, lng: calls.append((lat, lng)) or "Found, Place",
    )
    monkeypatch.setattr("time.sleep", lambda s: None)
    call_command("name_listing_locations")
    blank.refresh_from_db()
    named.refresh_from_db()
    assert len(calls) == 1, "only the unnamed listing should be looked up"
    assert blank.location_name == "Found, Place"
    assert named.location_name == "Already, Named"
