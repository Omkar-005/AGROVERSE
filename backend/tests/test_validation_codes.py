"""D4: DRF field errors carry their machine codes so clients can translate them."""

import pytest

from .conftest import client_for
from .factories import UserFactory


@pytest.mark.django_db
def test_field_errors_keep_the_message_and_add_a_parallel_code_map():
    user = UserFactory(role_code="agri_buyer")
    r = client_for(user).post("/api/v1/market/requirements/", {}, format="json")
    assert r.status_code == 400
    body = r.json()
    assert body["crop"], "no field errors came back at all"  # presence first
    assert isinstance(body["crop"][0], str)  # shape clients already read is unchanged
    assert body["_codes"]["crop"] == ["required"]
    assert set(body["_codes"]) <= set(body) - {"_codes"} | {"non_field_errors"}


@pytest.mark.django_db
def test_business_errors_and_non_validation_errors_are_untouched():
    user = UserFactory(role_code="agri_buyer")
    r = client_for(user).post("/api/v1/market/listings/", {}, format="json")
    assert r.status_code == 403  # permission error: no _codes, no change
    assert "_codes" not in r.json()
