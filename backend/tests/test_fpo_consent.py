"""Consent grant and revoke. Revocation blocks FPO access immediately, history stays."""

import pytest

from core.models import FPOMembership, MembershipConsentLog, Notification

from .conftest import client_for, drain, point_json
from .factories import FarmFactory, FPOFactory, MembershipFactory

pytestmark = pytest.mark.django_db


def invite(fpo_client, farmer):
    return fpo_client.post(
        "/api/v1/memberships/", {"farmer_username": farmer.user.username}, format="json"
    )


def grant(farmer_client, membership_id, scope="read"):
    return farmer_client.post(
        f"/api/v1/memberships/{membership_id}/grant-consent/", {"scope": scope}, format="json"
    )


def revoke(farmer_client, membership_id):
    return farmer_client.post(f"/api/v1/memberships/{membership_id}/revoke-consent/")


def test_invitation_alone_gives_the_fpo_no_access(fpo, farmer_a):
    farm = FarmFactory(owner=farmer_a)
    fpo_client = client_for(fpo.admin)
    r = invite(fpo_client, farmer_a)
    assert r.status_code == 201, r.content
    assert r.data["consent_granted"] is False
    assert fpo_client.get(f"/api/v1/farms/{farm.id}/").status_code == 404
    assert fpo_client.get("/api/v1/farms/").data["results"] == []
    assert fpo_client.get("/api/v1/farmers/").data["results"] == []
    drain()
    note = Notification.objects.get(recipient=farmer_a.user, kind="fpo.invited")
    assert note.params == {"fpo": fpo.name} and note.link_type == "membership"


def test_fpo_with_consent_can_read_member_farm_and_after_revocation_cannot(fpo, farmer_a):
    farm = FarmFactory(owner=farmer_a)
    fpo_client, farmer_client = client_for(fpo.admin), client_for(farmer_a.user)
    m_id = invite(fpo_client, farmer_a).data["id"]

    assert grant(farmer_client, m_id).status_code == 200
    ok = fpo_client.get(f"/api/v1/farms/{farm.id}/")
    assert ok.status_code == 200
    assert [f["id"] for f in fpo_client.get("/api/v1/farms/").data["results"]] == [str(farm.id)]
    assert fpo_client.get(f"/api/v1/farmers/{farmer_a.id}/").status_code == 200

    assert revoke(farmer_client, m_id).status_code == 200
    # Immediately blocked: same client, same token, no cache.
    assert fpo_client.get(f"/api/v1/farms/{farm.id}/").status_code == 404
    assert fpo_client.get("/api/v1/farms/").data["results"] == []
    assert fpo_client.get(f"/api/v1/farmers/{farmer_a.id}/").status_code == 404


def test_read_scope_cannot_write_but_manage_scope_can(fpo, farmer_a):
    farm = FarmFactory(owner=farmer_a)
    fpo_client, farmer_client = client_for(fpo.admin), client_for(farmer_a.user)
    m_id = invite(fpo_client, farmer_a).data["id"]
    url = f"/api/v1/farms/{farm.id}/"

    grant(farmer_client, m_id, scope="read")
    assert fpo_client.patch(url, {"name": "edited"}, format="json").status_code == 403
    assert fpo_client.delete(url).status_code == 403

    grant(farmer_client, m_id, scope="manage")
    assert fpo_client.patch(url, {"name": "edited"}, format="json").status_code == 200
    created = fpo_client.post(
        "/api/v1/farms/",
        {"name": "added by fpo", "location": point_json(), "farmer": str(farmer_a.id)},
        format="json",
    )
    assert created.status_code == 201, created.content


def test_revocation_blocks_writes_immediately(fpo, farmer_a):
    farm = FarmFactory(owner=farmer_a)
    fpo_client, farmer_client = client_for(fpo.admin), client_for(farmer_a.user)
    m_id = invite(fpo_client, farmer_a).data["id"]
    grant(farmer_client, m_id, scope="manage")
    assert (
        fpo_client.patch(f"/api/v1/farms/{farm.id}/", {"name": "a"}, format="json").status_code
        == 200
    )

    revoke(farmer_client, m_id)
    assert (
        fpo_client.patch(f"/api/v1/farms/{farm.id}/", {"name": "b"}, format="json").status_code
        == 404
    )
    assert fpo_client.delete(f"/api/v1/farms/{farm.id}/").status_code == 404
    denied = fpo_client.post(
        "/api/v1/farms/",
        {"name": "c", "location": point_json(), "farmer": str(farmer_a.id)},
        format="json",
    )
    assert denied.status_code == 403
    farm.refresh_from_db()
    assert farm.name == "a"


def test_revocation_keeps_history_intact(fpo, farmer_a):
    fpo_client, farmer_client = client_for(fpo.admin), client_for(farmer_a.user)
    m_id = invite(fpo_client, farmer_a).data["id"]
    grant(farmer_client, m_id, scope="manage")
    revoke(farmer_client, m_id)

    m = FPOMembership.objects.get(pk=m_id)  # row still exists
    assert m.consent_granted is False
    assert m.consent_granted_at is not None
    assert m.consent_revoked_at is not None
    actions = MembershipConsentLog.objects.filter(membership=m).values_list("action", flat=True)
    assert list(actions) == ["invited", "granted", "revoked"]
    # Both parties can still see the record and its history.
    assert [x["id"] for x in fpo_client.get("/api/v1/memberships/").data["results"]] == [m_id]
    hist = farmer_client.get(f"/api/v1/memberships/{m_id}/history/")
    assert [h["action"] for h in hist.data] == ["invited", "granted", "revoked"]


def test_regrant_after_revocation_restores_access_and_extends_history(fpo, farmer_a):
    farm = FarmFactory(owner=farmer_a)
    fpo_client, farmer_client = client_for(fpo.admin), client_for(farmer_a.user)
    m_id = invite(fpo_client, farmer_a).data["id"]
    grant(farmer_client, m_id)
    revoke(farmer_client, m_id)
    grant(farmer_client, m_id)
    assert fpo_client.get(f"/api/v1/farms/{farm.id}/").status_code == 200
    assert FPOMembership.objects.get(pk=m_id).consent_revoked_at is None
    assert MembershipConsentLog.objects.filter(membership_id=m_id).count() == 4


def test_revoking_twice_is_409(fpo, farmer_a):
    m = MembershipFactory(fpo=fpo, farmer=farmer_a)
    farmer_client = client_for(farmer_a.user)
    grant(farmer_client, m.id)
    assert revoke(farmer_client, m.id).status_code == 200
    assert revoke(farmer_client, m.id).status_code == 409


def test_consent_is_per_fpo(farmer_a):
    farm = FarmFactory(owner=farmer_a)
    fpo1, fpo2 = FPOFactory(), FPOFactory()
    m1 = MembershipFactory(fpo=fpo1, farmer=farmer_a)
    MembershipFactory(fpo=fpo2, farmer=farmer_a)
    grant(client_for(farmer_a.user), m1.id)
    assert client_for(fpo1.admin).get(f"/api/v1/farms/{farm.id}/").status_code == 200
    assert client_for(fpo2.admin).get(f"/api/v1/farms/{farm.id}/").status_code == 404


def test_farmer_cannot_touch_another_farmers_membership(fpo, farmer_a, farmer_b):
    m = MembershipFactory(fpo=fpo, farmer=farmer_a)
    b = client_for(farmer_b.user)
    assert grant(b, m.id).status_code == 404
    assert revoke(b, m.id).status_code == 404
    assert b.get(f"/api/v1/memberships/{m.id}/").status_code == 404
    m.refresh_from_db()
    assert m.consent_granted is False


def test_fpo_cannot_see_another_fpos_memberships(farmer_a):
    m = MembershipFactory(farmer=farmer_a)
    other = client_for(FPOFactory().admin)
    assert other.get("/api/v1/memberships/").data["results"] == []
    assert other.get(f"/api/v1/memberships/{m.id}/").status_code == 404


def test_duplicate_invitation_is_rejected(fpo, farmer_a):
    c = client_for(fpo.admin)
    assert invite(c, farmer_a).status_code == 201
    assert invite(c, farmer_a).status_code == 400


def test_invite_unknown_phone_is_404(fpo):
    r = client_for(fpo.admin).post(
        "/api/v1/memberships/", {"farmer_username": "nobody_here"}, format="json"
    )
    assert r.status_code == 404


def test_consent_requires_valid_scope(fpo, farmer_a):
    m = MembershipFactory(fpo=fpo, farmer=farmer_a)
    assert grant(client_for(farmer_a.user), m.id, scope="everything").status_code == 400


def test_database_refuses_consent_without_timestamp(fpo, farmer_a):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        MembershipFactory(fpo=fpo, farmer=farmer_a, consent_granted=True)
