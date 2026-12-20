"""demo_admin_1 has the whole platform-admin feature set, but only over demo data.

The demo admin signs in with the shared demo PIN, so every list it can read and every action it can
take is confined to records where nobody is a real person (404 for a missing object, 403 for a
document read, 404 for a PIN reset). Presence before absence: each check first asserts that the
admin could see or do something, so an empty result cannot pass for "nothing leaked".
"""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from core.models import AuditLog, Notification
from kisanmandi import services
from kisanmandi.models import Crop, SaleLot, SaleLotContribution

from .conftest import client_for, drain
from .factories import FarmerProfileFactory, FarmFactory, FPOFactory, MembershipFactory, UserFactory
from .test_khetisadhan import make_resource
from .test_kisanmandi import make_listing

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n%fake but correctly-prefixed\n"
LISTS = {
    "farmers": "/api/v1/farmers/",
    "farms": "/api/v1/farms/",
    "fpos": "/api/v1/fpos/",
    "memberships": "/api/v1/memberships/",
    "documents": "/api/v1/documents/",
    "listings": "/api/v1/market/listings/",
    "offers": "/api/v1/market/offers/",
    "orders": "/api/v1/market/orders/",
    "lots": "/api/v1/market/lots/",
    "resources": "/api/v1/equipment/resources/",
}


def ids(response):
    body = response.json()
    rows = body["results"] if isinstance(body, dict) else body
    return {str(r["id"]) for r in rows}


class World:
    """One full set of records. demo=True makes every person on them a demo person."""

    def __init__(self, demo):
        flag = {"is_demo_data": demo}
        self.farmer = FarmerProfileFactory(user=UserFactory(role_code="farmer", **flag))
        self.buyer = UserFactory(role_code="agri_buyer", **flag)
        self.fpo_admin = UserFactory(role_code="fpo", **flag)
        self.provider = UserFactory(role_code="machinery_provider", **flag)
        self.farm = FarmFactory(owner=self.farmer)
        self.fpo = FPOFactory(admin=self.fpo_admin)
        self.membership = MembershipFactory(fpo=self.fpo, farmer=self.farmer)
        self.listing = make_listing(self.farmer, quantity="20")
        self.offer = services.open_offer(self.buyer, self.listing.pk, "2", "19")
        self.order = services.place_order(self.buyer, self.listing.pk, "1")
        lot_listing = make_listing(self.farmer, quantity="5")
        self.lot = services.create_lot(
            self.fpo, Crop.objects.get(code="wheat"), lot_listing.unit, "Lot", "20"
        )
        SaleLotContribution.objects.create(lot=self.lot, listing=lot_listing, quantity=1)
        self.resource = make_resource(owner=self.provider)
        c = client_for(self.farmer.user)
        up = c.post(
            "/api/v1/documents/",
            {
                "doc_type": "land_record",
                "file": SimpleUploadedFile("a.pdf", PDF, content_type="application/pdf"),
            },
            format="multipart",
        )
        assert up.status_code == 201, up.content
        self.document = up.data["id"]

    def expected(self):
        return {
            "farmers": str(self.farmer.pk),
            "farms": str(self.farm.pk),
            "fpos": str(self.fpo.pk),
            "memberships": str(self.membership.pk),
            "documents": self.document,
            "listings": str(self.listing.pk),
            "offers": str(self.offer.pk),
            "orders": str(self.order.pk),
            "lots": str(self.lot.pk),
            "resources": str(self.resource.pk),
        }


@pytest.fixture
def real_admin():
    return UserFactory(role_code="platform_admin")


@pytest.fixture
def demo_admin():
    return UserFactory(role_code="platform_admin", is_demo_data=True)


def test_every_admin_screen_gives_the_demo_admin_what_the_real_admin_gets(real_admin, demo_admin):
    """The audit: same status and the same rows on every admin list, when all data is demo."""
    world = World(demo=True)
    for name, url in LISTS.items():
        real = client_for(real_admin).get(url)
        demo = client_for(demo_admin).get(url)
        assert real.status_code == 200, (name, real.content)
        assert ids(real), f"{name}: the real admin saw nothing, so the comparison proves nothing"
        assert demo.status_code == real.status_code, name
        assert ids(demo) == ids(real), name
        assert world.expected()[name] in ids(demo), name


def test_the_demo_admin_never_sees_a_record_with_a_real_person_on_it(real_admin, demo_admin):
    demo_world, real_world = World(demo=True), World(demo=False)
    for name, url in LISTS.items():
        seen_by_real = ids(client_for(real_admin).get(url))
        seen_by_demo = ids(client_for(demo_admin).get(url))
        assert demo_world.expected()[name] in seen_by_demo, name  # presence: it saw its own
        assert real_world.expected()[name] in seen_by_real, name  # the real admin sees both
        assert real_world.expected()[name] not in seen_by_demo, name


def test_a_record_that_mixes_demo_and_real_people_is_hidden_from_the_demo_admin(demo_admin):
    demo_world = World(demo=True)
    real_buyer = UserFactory(role_code="agri_buyer")
    mixed = services.place_order(real_buyer, demo_world.listing.pk, "1")  # real buyer, demo seller
    c = client_for(demo_admin)
    seen = ids(c.get(LISTS["orders"]))
    assert str(demo_world.order.pk) in seen
    assert str(mixed.pk) not in seen
    assert c.get(f"/api/v1/market/orders/{mixed.pk}/").status_code == 404


def test_the_demo_admin_can_act_on_demo_records(real_admin, demo_admin):
    world = World(demo=True)
    c = client_for(demo_admin)
    # an order action (cancel is open to either side, so an admin may do it)
    assert c.post(f"/api/v1/market/orders/{world.order.pk}/cancel/").status_code == 200
    # a farm for a demo farmer
    r = c.post(
        "/api/v1/farms/",
        {
            "farmer": str(world.farmer.pk), "name": "Added by admin",
            "location": {"type": "Point", "coordinates": [73.8, 19.9]},
            "area": "1.000", "area_unit": "acre",
        },
        format="json",
    )  # fmt: skip
    assert r.status_code == 201, r.content
    # a document, with a reason code
    url = f"/api/v1/documents/{world.document}/signed-url/?reason=KYC_REVIEW"
    assert c.get(url).status_code == 200
    assert AuditLog.objects.filter(action="document.read", actor=demo_admin).count() == 1
    drain()
    assert (
        Notification.objects.filter(
            recipient=world.farmer.user, kind="document.read_by_admin"
        ).count()
        == 1
    )
    # a PIN reset
    reset = c.post(
        "/api/v1/auth/reset-pin/", {"username": world.farmer.user.username}, format="json"
    )
    assert reset.status_code == 200 and reset.data["temporary_pin"]


def test_the_demo_admin_is_refused_every_action_on_a_real_person(demo_admin):
    real = World(demo=False)
    demo = World(demo=True)
    c = client_for(demo_admin)
    # presence: the same calls work on the demo world
    assert c.get(f"/api/v1/farmers/{demo.farmer.pk}/").status_code == 200
    assert (
        c.get(f"/api/v1/documents/{demo.document}/signed-url/?reason=KYC_REVIEW").status_code == 200
    )
    # then every one is refused for the real world
    assert c.get(f"/api/v1/farmers/{real.farmer.pk}/").status_code == 404
    assert (
        c.patch(f"/api/v1/farmers/{real.farmer.pk}/", {"village": "x"}, format="json").status_code
        == 404
    )
    assert c.get(f"/api/v1/farms/{real.farm.pk}/").status_code == 404
    assert c.get(f"/api/v1/fpos/{real.fpo.pk}/").status_code == 404
    assert c.get(f"/api/v1/memberships/{real.membership.pk}/").status_code == 404
    assert c.get(f"/api/v1/documents/{real.document}/").status_code == 404
    assert (
        c.get(f"/api/v1/documents/{real.document}/signed-url/?reason=KYC_REVIEW").status_code == 403
    )
    assert c.get(f"/api/v1/market/listings/{real.listing.pk}/").status_code == 404
    assert c.post(f"/api/v1/market/orders/{real.order.pk}/cancel/").status_code == 404
    assert (
        c.post(
            "/api/v1/auth/reset-pin/", {"username": real.farmer.user.username}, format="json"
        ).status_code
        == 404
    )
    farm = c.post(
        "/api/v1/farms/",
        {
            "farmer": str(real.farmer.pk), "name": "x",
            "location": {"type": "Point", "coordinates": [73.8, 19.9]},
            "area": "1.000", "area_unit": "acre",
        },
        format="json",
    )  # fmt: skip
    assert farm.status_code == 403
    real.farmer.user.refresh_from_db()
    assert real.farmer.user.must_change_pin is False
    real.order.refresh_from_db()
    assert real.order.status == "pending"
    assert not AuditLog.objects.filter(target_id=real.document).exists()
    assert not Notification.objects.filter(recipient=real.farmer.user).exists()


@override_settings(DEMO_LOGIN_ENABLED=True)
def test_the_real_admin_is_not_confined(real_admin):
    real, demo = World(demo=False), World(demo=True)
    c = client_for(real_admin)
    assert c.get(f"/api/v1/farmers/{real.farmer.pk}/").status_code == 200
    assert c.get(f"/api/v1/farmers/{demo.farmer.pk}/").status_code == 200
    url = f"/api/v1/documents/{real.document}/signed-url/?reason=KYC_REVIEW"
    assert c.get(url).status_code == 200
    assert SaleLot.objects.count() == 2
