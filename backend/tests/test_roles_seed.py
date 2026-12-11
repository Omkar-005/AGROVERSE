import pytest

from core.models import Role, Unit

pytestmark = pytest.mark.django_db

EIGHT = {
    "farmer", "fpo", "agri_buyer", "industrial_buyer", "machinery_provider", "labour_provider",
    "scheme_admin", "platform_admin",
}  # fmt: skip


def test_eight_roles_seeded_by_migration():
    assert set(Role.objects.values_list("code", flat=True)) == EIGHT


REAL_ENGINE = "django.contrib.gis.db.backends.postgis"


def test_units_seeded_with_decimal_factors():
    assert Unit.objects.get(code="quintal").to_base == 100
    assert Unit.objects.get(code="acre").dimension == "area"


def test_postgis_and_btree_gist_created_by_migration():
    from django.conf import settings
    from django.db import connection

    with connection.cursor() as c:
        c.execute("SELECT extname FROM pg_extension")
        names = {r[0] for r in c.fetchall()}
    needed = {"postgis", "btree_gist"}
    if not needed <= names and settings.DATABASES["default"]["ENGINE"] != REAL_ENGINE:
        # The local verification shim has no PostGIS; say so rather than stay red. On the real
        # engine (Docker) a missing extension is a genuine failure, so the assert below runs.
        pytest.skip("requires PostGIS and btree_gist - see VERIFY_ON_DOCKER.md step 2")
    assert needed <= names
