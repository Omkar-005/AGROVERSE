import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from core.models import AuditLog

from .conftest import client_for
from .factories import FPOFactory, MembershipFactory

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n%fake but correctly-prefixed\n"


def upload(c, data=PDF, name="7-12.pdf", ctype="application/pdf"):
    return c.post(
        "/api/v1/documents/",
        {"doc_type": "land_record", "file": SimpleUploadedFile(name, data, content_type=ctype)},
        format="multipart",
    )


def test_farmer_uploads_and_downloads_via_signed_url(farmer_a):
    c = client_for(farmer_a.user)
    r = upload(c)
    assert r.status_code == 201, r.content
    assert "file" not in r.data  # no public path is ever returned
    signed = c.get(f"/api/v1/documents/{r.data['id']}/signed-url/")
    assert signed.status_code == 200
    dl = client_for(None).get(signed.data["url"])  # anonymous: the token is the credential
    assert dl.status_code == 200
    assert b"".join(dl.streaming_content) == PDF
    assert dl["Cache-Control"] == "private, no-store"
    assert not AuditLog.objects.exists()  # owner reads are not audited


def test_bad_type_and_fake_extension_rejected(farmer_a):
    c = client_for(farmer_a.user)
    assert upload(c, b"MZ\x90\x00 exe", "x.pdf", "application/pdf").status_code == 400
    assert upload(c, PDF, "x.exe", "application/x-msdownload").status_code == 400


def test_oversize_rejected(farmer_a, settings):
    settings.DOCUMENT_MAX_BYTES = 10
    assert upload(client_for(farmer_a.user), PDF + b"x" * 50).status_code == 400


def test_tampered_and_expired_tokens_are_refused(farmer_a, settings):
    c = client_for(farmer_a.user)
    doc_id = upload(c).data["id"]
    url = c.get(f"/api/v1/documents/{doc_id}/signed-url/").data["url"]
    anon = client_for(None)
    assert anon.get(url + "tampered").status_code == 403
    assert anon.get("/api/v1/documents/download/").status_code == 403
    settings.DOCUMENT_URL_TTL_SECONDS = -1  # already expired
    assert anon.get(url).status_code == 403


def test_other_farmer_cannot_see_or_sign_a_document(farmer_a, farmer_b):
    doc_id = upload(client_for(farmer_a.user)).data["id"]
    b = client_for(farmer_b.user)
    assert b.get(f"/api/v1/documents/{doc_id}/").status_code == 404
    assert b.get(f"/api/v1/documents/{doc_id}/signed-url/").status_code == 404
    assert b.get("/api/v1/documents/").data["results"] == []


def test_fpo_never_sees_documents_even_with_consent(farmer_a):
    doc_id = upload(client_for(farmer_a.user)).data["id"]
    m = MembershipFactory(
        fpo=FPOFactory(),
        farmer=farmer_a,
        consent_granted=True,
        consent_granted_at=timezone.now(),
        scope="manage",
    )
    fpo_client = client_for(m.fpo.admin)
    assert fpo_client.get("/api/v1/documents/").status_code == 403
    assert fpo_client.get(f"/api/v1/documents/{doc_id}/signed-url/").status_code == 403


def test_admin_read_requires_reason_and_writes_audit_row(farmer_a, admin_user):
    doc_id = upload(client_for(farmer_a.user)).data["id"]
    admin = client_for(admin_user)
    url = f"/api/v1/documents/{doc_id}/signed-url/"
    assert admin.get(url).status_code == 400
    assert admin.get(url + "?reason=because").status_code == 400
    assert not AuditLog.objects.exists()
    ok = admin.get(url + "?reason=KYC_REVIEW")
    assert ok.status_code == 200
    row = AuditLog.objects.get()
    assert row.actor_id == admin_user.id
    assert row.action == "document.read"
    assert row.reason_code == "KYC_REVIEW"
    assert str(row.target_id) == doc_id
    assert row.target_type == "Document"


def test_no_media_url_is_configured():
    """Files have no public URL. (Django rewrites an empty MEDIA_URL to '/' at read time, so
    check that the project never defines one.)"""
    from config.settings import base

    assert not hasattr(base, "MEDIA_URL")


@pytest.mark.django_db
def test_a_retried_document_upload_is_stored_once():
    from io import BytesIO

    from core.models import Document

    from .factories import FarmerProfileFactory

    farmer = FarmerProfileFactory()
    c = client_for(farmer.user)

    def upload():
        f = BytesIO(b"%PDF-1.4 test")
        f.name = "land.pdf"
        return c.post(
            "/api/v1/documents/",
            {"doc_type": "land_record", "file": f},
            format="multipart",
            HTTP_IDEMPOTENCY_KEY="doc-1",
        )

    first, second = upload(), upload()
    assert first.status_code == 201, first.content
    assert Document.objects.filter(owner=farmer).count() == 1  # created, and only once
    assert second.status_code == 201 and second["Idempotent-Replay"] == "true"
    assert second.json()["id"] == first.json()["id"]
