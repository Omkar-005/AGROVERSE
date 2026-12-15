"""SmsGatewayOTPBackend: the request it sends, and what happens when the phone is unreachable.

The network is faked; nothing here sends a real SMS.
"""

import base64
import json
import urllib.error

import pytest

from core import otp
from core.models import OTPChallenge

pytestmark = pytest.mark.django_db

PHONE = "+919876543210"


class FakeResp:
    def __init__(self, status=202):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def gateway(settings, monkeypatch):
    settings.OTP_BACKEND = "core.otp.SmsGatewayOTPBackend"
    settings.SMS_GATEWAY_URL = "http://192.168.1.50:8080/message"
    settings.SMS_GATEWAY_USER = "sms"
    settings.SMS_GATEWAY_PASSWORD = "secret-pw"
    sent = []

    def fake_urlopen(req, timeout=None):
        sent.append((req, timeout))
        return FakeResp(202)

    monkeypatch.setattr(otp.urllib.request, "urlopen", fake_urlopen)
    return sent


def test_sends_the_code_to_the_phone_with_basic_auth(gateway):
    otp.issue_otp(PHONE)
    assert len(gateway) == 1  # presence first: a request really went out
    req, timeout = gateway[0]
    assert req.full_url == "http://192.168.1.50:8080/message"
    assert req.get_method() == "POST"
    assert timeout == 8
    assert req.headers["Authorization"] == "Basic " + base64.b64encode(b"sms:secret-pw").decode()
    body = json.loads(req.data)
    assert body["phoneNumbers"] == [PHONE]
    text = body["textMessage"]["text"]
    assert "AGROVERSE" in text
    code = text.split(" ", 1)[0]
    assert len(code) == 6 and code.isdigit()
    # the code that was sent is the one that verifies
    otp.verify_otp(PHONE, code)


def test_unreachable_phone_raises_without_leaking_the_code_and_frees_the_attempt(
    settings, monkeypatch, gateway, caplog
):
    seen = []

    def boom(req, timeout=None):
        seen.append(json.loads(req.data)["textMessage"]["text"])
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(otp.urllib.request, "urlopen", boom)
    with pytest.raises(otp.OTPDeliveryError) as exc:
        otp.issue_otp(PHONE)
    assert len(seen) == 1  # presence first: the send was attempted with a real code
    code = seen[0].split(" ", 1)[0]
    assert len(code) == 6
    assert code not in str(exc.value)
    # the operator can see why it failed, and the log still does not carry the code
    failure_logs = [
        r.getMessage() for r in caplog.records if "OTP delivery failed" in r.getMessage()
    ]
    assert len(failure_logs) == 1 and "unreachable" in failure_logs[0]
    assert code not in failure_logs[0]
    assert OTPChallenge.objects.filter(phone=PHONE).count() == 0


def test_http_error_from_the_gateway_is_a_delivery_error(monkeypatch, gateway):
    def bad(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(otp.urllib.request, "urlopen", bad)
    with pytest.raises(otp.OTPDeliveryError, match="401"):
        otp.issue_otp(PHONE)


def test_missing_configuration_is_a_delivery_error_not_a_crash(settings, gateway):
    settings.SMS_GATEWAY_URL = ""
    with pytest.raises(otp.OTPDeliveryError, match="not configured"):
        otp.issue_otp(PHONE)
    assert gateway == []


def test_api_answers_503_with_a_translatable_code_and_does_not_burn_the_hourly_limit(
    client, monkeypatch, gateway
):
    def boom(req, timeout=None):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(otp.urllib.request, "urlopen", boom)
    for _ in range(7):  # more than OTP_MAX_PER_HOUR (5): failures must not count
        r = client.post("/api/v1/auth/otp/request/", {"phone": "9876543210"}, format="json")
        assert r.status_code == 503
    body = r.json()
    assert body["code"] == "sms_unavailable"
    assert OTPChallenge.objects.count() == 0
