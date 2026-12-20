"""In-app notifications through the coordination outbox.

Presence before absence: every "nobody else was told" check first proves that the right person
WAS told, so a broken handler (nothing created at all) cannot satisfy it.
"""

import json
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone

from coordination.models import CoordinationEvent
from coordination.tasks import process_event
from core import notifications
from core.models import FarmerProfile, Notification
from khetisadhan.models import Booking

from .conftest import client_for, drain
from .factories import FarmerProfileFactory, UserFactory
from .test_advance_and_phone import ORDERS, PHONE, placed
from .test_khetisadhan import at, make_crew, make_resource
from .test_kisanmandi import make_listing

pytestmark = pytest.mark.django_db

OFFERS = "/api/v1/market/offers/"
BOOKINGS = "/api/v1/equipment/bookings/"


def mine(user):
    return list(Notification.objects.filter(recipient=user).order_by("created_at"))


def kinds(user):
    return [n.kind for n in mine(user)]


class Told:
    """Counts notifications per user around one action."""

    def __init__(self, *users):
        drain()  # anything queued by the set-up is delivered first, so it is not counted
        self.users = users
        self.before = {u.pk: Notification.objects.filter(recipient=u).count() for u in users}

    def new(self, user):
        drain()
        return list(Notification.objects.filter(recipient=user).order_by("created_at"))[
            self.before[user.pk] :
        ]

    def only(self, kind, who):
        got = self.new(who)
        assert [n.kind for n in got] == [kind], f"{who} should have exactly one {kind}: {got}"
        for other in self.users:
            if other.pk != who.pk:
                assert self.new(other) == [], f"{other} must not be told about {kind}"
        return got[0]


def ready_order(pct=20):
    listing, bc, fc, oid = placed()
    from .test_advance_and_phone import confirm

    assert confirm(fc, oid, pct).status_code == 200
    return listing, bc, fc, oid


# ---- orders -------------------------------------------------------------------------------


def test_every_order_event_tells_exactly_the_right_person():
    listing = make_listing(quantity="10", price="1900.00")
    farmer, buyer = listing.farmer.user, UserFactory(role_code="agri_buyer")
    bc, fc = client_for(buyer), client_for(farmer)

    t = Told(farmer, buyer)
    r = bc.post(ORDERS, {"listing": str(listing.pk), "quantity": "4"}, format="json")
    assert r.status_code == 201, r.content
    oid = r.json()["id"]
    note = t.only("order.placed", farmer)
    assert note.link_type == "order" and str(note.link_id) == oid
    assert note.params["crop"] == "wheat" and note.params["unit"] == "quintal"

    t = Told(farmer, buyer)
    assert (
        fc.post(f"{ORDERS}{oid}/confirm/", {"advance_percent": 20}, format="json").status_code
        == 200
    )
    t.only("order.confirmed", buyer)

    t = Told(farmer, buyer)
    assert fc.post(f"{ORDERS}{oid}/advance-received/").status_code == 200
    n = t.only("order.advance_received", buyer)
    assert n.params["amount"] == "1520.00"

    t = Told(farmer, buyer)
    r = bc.post(f"{ORDERS}{oid}/payments/", {"amount": "1000", "method": "cash"}, format="json")
    assert r.status_code == 201, r.content
    t.only("order.payment_recorded", farmer)

    pid = r.json()["id"]
    t = Told(farmer, buyer)
    assert fc.post(f"/api/v1/market/payments/{pid}/acknowledge/").status_code == 200
    t.only("order.payment_acknowledged", buyer)
    t = Told(farmer, buyer)
    assert fc.post(f"/api/v1/market/payments/{pid}/acknowledge/").status_code == 200
    assert t.new(buyer) == [] and t.new(farmer) == []  # a second acknowledge tells nobody

    t = Told(farmer, buyer)
    r = fc.post(
        f"{ORDERS}{oid}/dispatch/",
        {"transporter": "Patil", "vehicle_number": "MH15"},
        format="json",
    )
    assert r.status_code == 200, r.content
    t.only("order.dispatched", buyer)

    t = Told(farmer, buyer)
    assert fc.post(f"{ORDERS}{oid}/deliver/").status_code == 200
    t.only("order.delivered", buyer)

    t = Told(farmer, buyer)
    assert bc.post(f"{ORDERS}{oid}/complete/").status_code == 200
    t.only("order.completed", farmer)


def test_a_cancel_tells_the_other_side_whichever_side_cancelled():
    from kisanmandi.models import Order

    listing, bc, fc, oid = placed()
    farmer, buyer = listing.farmer.user, Order.objects.get(pk=oid).buyer
    t = Told(farmer, buyer)
    assert bc.post(f"{ORDERS}{oid}/cancel/").status_code == 200
    t.only("order.cancelled", farmer)

    listing2, bc2, fc2, oid2 = placed()
    farmer2, buyer2 = listing2.farmer.user, Order.objects.get(pk=oid2).buyer
    t = Told(farmer2, buyer2)
    assert fc2.post(f"{ORDERS}{oid2}/cancel/").status_code == 200
    t.only("order.cancelled", buyer2)


# ---- offers -------------------------------------------------------------------------------


def test_offer_received_countered_accepted_and_rejected():
    listing = make_listing(quantity="10", price="20.00")
    farmer, buyer = listing.farmer.user, UserFactory(role_code="agri_buyer")
    bc, fc = client_for(buyer), client_for(farmer)

    t = Told(farmer, buyer)
    r = bc.post(
        OFFERS,
        {"listing": str(listing.pk), "quantity": "5", "price_per_unit": "18.00"},
        format="json",
    )
    assert r.status_code == 201, r.content
    oid = r.json()["id"]
    n = t.only("offer.received", farmer)
    assert n.link_type == "offer" and str(n.link_id) == oid

    t = Told(farmer, buyer)
    r = fc.post(
        f"{OFFERS}{oid}/counter/", {"quantity": "5", "price_per_unit": "19.00"}, format="json"
    )
    assert r.status_code == 200, r.content
    t.only("offer.countered", buyer)

    t = Told(farmer, buyer)
    r = bc.post(f"{OFFERS}{oid}/accept/")
    assert r.status_code == 200, r.content
    n = t.only("offer.accepted", farmer)
    assert n.link_type == "order" and str(n.link_id) == r.json()["id"]

    other = UserFactory(role_code="agri_buyer")
    t = Told(farmer, other)
    r = client_for(other).post(
        OFFERS,
        {"listing": str(listing.pk), "quantity": "2", "price_per_unit": "10.00"},
        format="json",
    )
    assert r.status_code == 201, r.content
    drain()
    t = Told(farmer, other)
    assert fc.post(f"{OFFERS}{r.json()['id']}/reject/").status_code == 200
    t.only("offer.rejected", other)


# ---- bookings (machinery and labour) -------------------------------------------------------


@pytest.mark.parametrize("labour", [False, True])
def test_booking_requested_confirmed_and_refused(labour):
    resource = make_crew() if labour else make_resource()
    owner = resource.owner
    requester = FarmerProfileFactory().user
    rc, oc = client_for(requester), client_for(owner)
    body = {
        "resource": str(resource.pk),
        "starts_at": at(0).isoformat(),
        "ends_at": at(4).isoformat(),
    }
    if labour:
        body["quantity"] = "3"

    t = Told(owner, requester)
    r = rc.post(BOOKINGS, body, format="json")
    assert r.status_code == 201, r.content
    bid = r.json()["id"]
    n = t.only("booking.requested", owner)
    assert n.link_type == "booking" and str(n.link_id) == bid
    assert n.params["resource"] == resource.name

    t = Told(owner, requester)
    assert oc.post(f"{BOOKINGS}{bid}/approve/").status_code == 200
    t.only("booking.confirmed", requester)

    body2 = {**body, "starts_at": at(48).isoformat(), "ends_at": at(52).isoformat()}
    r2 = rc.post(BOOKINGS, body2, format="json")
    assert r2.status_code == 201, r2.content
    drain()
    t = Told(owner, requester)
    assert (
        oc.post(f"{BOOKINGS}{r2.json()['id']}/reject/", {"note": "x"}, format="json").status_code
        == 200
    )
    t.only("booking.refused", requester)
    assert Booking.objects.count() == 2


# ---- documents and invitations --------------------------------------------------------------


def test_an_admin_reading_a_document_tells_the_farmer_without_the_reason():
    farmer = FarmerProfileFactory()
    fc = client_for(farmer.user)
    up = fc.post(
        "/api/v1/documents/",
        {
            "doc_type": "land_record",
            "file": SimpleUploadedFile("a.pdf", b"%PDF-1.4\nx\n", content_type="application/pdf"),
        },
        format="multipart",
    )
    assert up.status_code == 201, up.content
    doc_id = up.data["id"]
    admin = UserFactory(role_code="platform_admin")
    drain()
    assert mine(farmer.user) == []  # the owner's own read tells nobody

    assert fc.get(f"/api/v1/documents/{doc_id}/signed-url/").status_code == 200
    drain()
    assert mine(farmer.user) == []

    t = Told(farmer.user, admin)
    r = client_for(admin).get(f"/api/v1/documents/{doc_id}/signed-url/?reason=KYC_REVIEW")
    assert r.status_code == 200, r.content
    n = t.only("document.read_by_admin", farmer.user)
    assert n.params == {"doc_type": "land_record"}
    assert "KYC" not in json.dumps(n.params) and n.link_type == "document"


def test_an_fpo_invitation_tells_the_farmer_only():
    from .factories import FPOFactory
    from .test_fpo_consent import invite

    fpo = FPOFactory()
    farmer = FarmerProfileFactory()
    t = Told(farmer.user, fpo.admin)
    assert invite(client_for(fpo.admin), farmer).status_code == 201
    t.only("fpo.invited", farmer.user)


def test_a_pin_reset_tells_nobody():
    admin = UserFactory(role_code="platform_admin")
    account = UserFactory(role_code="farmer", username="asha_k")
    t = Told(admin, account)
    r = client_for(admin).post("/api/v1/auth/reset-pin/", {"username": "asha_k"}, format="json")
    assert r.status_code == 200, r.content
    from core.models import AuditLog

    assert AuditLog.objects.filter(action="pin.reset").exists()  # the reset did happen
    assert t.new(account) == [] and t.new(admin) == []


# ---- idempotence --------------------------------------------------------------------------


def test_a_retried_event_creates_no_second_notification():
    listing, bc, fc, oid = placed()
    farmer = listing.farmer.user
    drain()
    assert kinds(farmer) == ["order.placed"]  # present first
    event = CoordinationEvent.objects.get(event_type=notifications.EVENT_TYPE)
    assert event.processed_at is not None

    process_event(event)  # the same event handed to the handler again
    drain()
    assert kinds(farmer) == ["order.placed"]

    event.processed_at = None
    event.save(update_fields=["processed_at"])
    drain()  # the whole event picked up again by the drain
    assert kinds(farmer) == ["order.placed"]

    # Even a handler that ignored the delivery log could not duplicate: the table refuses it.
    notifications.on_notification_event(event)
    assert kinds(farmer) == ["order.placed"]
    assert Notification.objects.filter(source_event=event.id).count() == 1


def test_an_idempotent_http_retry_of_the_action_tells_once():
    listing = make_listing(quantity="10")
    farmer, buyer = listing.farmer.user, UserFactory(role_code="agri_buyer")
    bc = client_for(buyer)
    body = {"listing": str(listing.pk), "quantity": "2"}
    a = bc.post(ORDERS, body, format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    b = bc.post(ORDERS, body, format="json", HTTP_IDEMPOTENCY_KEY="k-1")
    assert a.status_code == 201 and a.json()["id"] == b.json()["id"]
    drain()
    assert kinds(farmer) == ["order.placed"]


def test_the_event_is_written_in_the_actions_transaction_and_rolls_back_with_it():
    user = UserFactory()
    before = CoordinationEvent.objects.count()
    with pytest.raises(RuntimeError), transaction.atomic():
        notifications.notify_users("order.placed", [user], source_module="kisanmandi")
        assert CoordinationEvent.objects.count() == before + 1  # present first
        raise RuntimeError("the action failed after queueing")
    assert CoordinationEvent.objects.count() == before
    drain()
    assert mine(user) == []


# ---- privacy ------------------------------------------------------------------------------


def test_no_notification_carries_a_phone_number_pin_or_reason():
    listing, bc, fc, oid = ready_order()
    assert FarmerProfile.objects.get(pk=listing.farmer_id).contact_phone == PHONE  # it exists
    fc.post(f"{ORDERS}{oid}/advance-received/")
    bc.post(f"{ORDERS}{oid}/payments/", {"amount": "500", "method": "cash"}, format="json")
    drain()
    rows = list(Notification.objects.all())
    assert len(rows) >= 4  # presence first
    blob = json.dumps([[n.kind, n.params, n.link_type] for n in rows])
    assert PHONE not in blob and "9876" not in blob
    for n in rows:
        assert set(n.params) <= notifications.ALLOWED_PARAMS


@pytest.mark.parametrize(
    "key", ["phone", "contact_phone", "pin", "temporary_pin", "reason", "note"]
)
def test_a_forbidden_parameter_cannot_be_queued(key):
    user = UserFactory()
    with pytest.raises(notifications.NotificationError):
        notifications.notify_users(
            "order.placed", [user], source_module="kisanmandi", params={key: "x"}
        )
    assert CoordinationEvent.objects.filter(event_type=notifications.EVENT_TYPE).count() == 0
    with pytest.raises(notifications.NotificationError):
        notifications.notify_users("not.a.kind", [user], source_module="kisanmandi")


# ---- endpoints ----------------------------------------------------------------------------


def two_users_with_one_each():
    a, b = UserFactory(), UserFactory()
    notifications.notify_users("order.placed", [a], source_module="kisanmandi")
    notifications.notify_users("order.placed", [b], source_module="kisanmandi")
    drain()
    return a, b, mine(a)[0], mine(b)[0]


def test_list_is_own_only_newest_first_paginated_with_unread_count():
    a, b, na, nb = two_users_with_one_each()
    notifications.notify_users("order.confirmed", [a], source_module="kisanmandi")
    drain()
    r = client_for(a).get("/api/v1/notifications/")
    assert r.status_code == 200
    data = r.json()
    ids = [n["id"] for n in data["results"]]
    assert len(ids) == 2 and str(nb.pk) not in ids  # presence first, then absence
    assert data["results"][0]["kind"] == "order.confirmed"  # newest first
    assert data["unread_count"] == 2 and "count" in data
    assert set(data["results"][0]) == {
        "id", "kind", "params", "link_type", "link_id", "read_at", "created_at",
    }  # fmt: skip


def test_nobody_can_read_or_mark_another_users_notification():
    a, b, na, nb = two_users_with_one_each()
    ca = client_for(a)
    assert ca.post(f"/api/v1/notifications/{na.pk}/read/").status_code == 200  # own works
    assert ca.post(f"/api/v1/notifications/{nb.pk}/read/").status_code == 404
    assert Notification.objects.get(pk=nb.pk).read_at is None
    assert ca.post("/api/v1/notifications/read-all/").status_code == 200
    assert Notification.objects.get(pk=nb.pk).read_at is None  # read-all never reaches b's
    assert client_for(None).get("/api/v1/notifications/").status_code in (401, 403)


def test_unread_count_drops_after_read_and_read_all_and_reads_are_retry_safe():
    a = UserFactory()
    for _ in range(3):
        notifications.notify_users("order.placed", [a], source_module="kisanmandi")
    drain()
    c = client_for(a)
    assert c.get("/api/v1/notifications/unread-count/").json() == {"unread_count": 3}
    first = mine(a)[0]
    assert c.post(f"/api/v1/notifications/{first.pk}/read/").status_code == 200
    stamp = Notification.objects.get(pk=first.pk).read_at
    assert stamp is not None
    assert c.post(f"/api/v1/notifications/{first.pk}/read/").status_code == 200  # retry
    assert Notification.objects.get(pk=first.pk).read_at == stamp
    assert c.get("/api/v1/notifications/unread-count/").json() == {"unread_count": 2}
    r = c.post("/api/v1/notifications/read-all/")
    assert r.json() == {"marked": 2, "unread_count": 0}
    assert c.post("/api/v1/notifications/read-all/").json()["marked"] == 0
    assert c.get("/api/v1/notifications/").json()["unread_count"] == 0


# ---- retention ----------------------------------------------------------------------------


def test_read_notifications_older_than_90_days_are_deleted_and_nothing_else():
    a = UserFactory()
    for _ in range(4):
        notifications.notify_users("order.placed", [a], source_module="kisanmandi")
    drain()
    old_read, recent_read, old_unread, new_unread = mine(a)
    now = timezone.now()
    Notification.objects.filter(pk=old_read.pk).update(read_at=now - timedelta(days=91))
    Notification.objects.filter(pk=recent_read.pk).update(read_at=now - timedelta(days=89))
    Notification.objects.filter(pk=old_unread.pk).update(created_at=now - timedelta(days=200))
    assert Notification.objects.count() == 4  # present first
    call_command("prune_notifications")
    left = set(Notification.objects.values_list("pk", flat=True))
    assert left == {recent_read.pk, old_unread.pk, new_unread.pk}  # unread is never deleted
    assert notifications.delete_old_read() == 0  # safe to run twice
