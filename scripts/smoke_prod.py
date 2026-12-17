#!/usr/bin/env python3
"""End-to-end smoke journey against a running AGROVERSE stack (standard library only).

    python3 scripts/smoke_prod.py [BASE_URL]        # default http://localhost:8080
    make smoke

STATUS: run 2026-12-16 against the production compose stack, 28/28 steps passed (recorded in
docs/TEST_STATUS.md). It does not cover the admin-read AuditLog row or the machinery double-booking 409.

Prerequisites
  * `docker compose -f docker-compose.prod.yml up -d --build` is healthy.
  * Reference data seeded: `exec backend python manage.py seed_schemes` (crops and units come from
    migrations). No demo data is needed, and none is created: the script registers two throwaway
    users with random phone numbers. Those rows are real rows in that database (is_demo_data is
    False); run it against a disposable stack or a database you are happy to leave them in.

OTPs: the console OTP backend prints `[AGROVERSE OTP] +91XXXXXXXXXX: 123456` to the backend
container log. Phone numbers are normalised to +91 by the API, so the log carries +91 + the ten
digits you sent. Override the log command with SMOKE_OTP_CMD if your compose file differs.

Every step prints its HTTP status. Each absence check (a thing must NOT be there) runs only after
a presence check proving the thing it searches through was non-empty (CLAUDE.md test rule).
Exit status is 0 only if every step passed.
"""

from __future__ import annotations

import base64
import json
import os
import random
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")
API = BASE + "/api/v1"
OTP_CMD = os.environ.get(
    "SMOKE_OTP_CMD",
    "docker compose -f docker-compose.prod.yml logs --no-log-prefix backend",
)

# A real 16x16 JPEG (about 0.6 KB), standing in for a phone photo already compressed client-side
# to under 300 KB. Pillow validates it as an image on the server.
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAA0JCgsKCA0LCgsODg0PEyAVExISEyccHhcgLikxMC4pLSwzOko+MzZGNywtQFdBRkxOUlNSMj5aYVpQYEpRUk//2wBDAQ4ODhMREyYVFSZPNS01T09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT09PT0//wAARCAAQABADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDJooorhPMP/9k="
)

RESULTS: list[tuple[str, bool, str]] = []


class Resp:
    def __init__(self, status: int, headers, body: bytes):
        self.status, self.headers, self.body = status, headers, body

    def json(self):
        return json.loads(self.body.decode() or "null")


def call(method, url, *, token=None, body=None, headers=None, multipart=None):
    h = dict(headers or {})
    data = None
    if token:
        h["Authorization"] = f"Bearer {token}"
    if multipart is not None:
        fields, (fname, fkey, ctype, content) = multipart
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in fields.items():
            parts.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
            )
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{fkey}"; filename="{fname}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n".encode()
            + content
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        data = b"".join(parts)
        h["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return Resp(r.status, r.headers, r.read())
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.headers, e.read())
    except urllib.error.URLError as e:
        print(f"FATAL cannot reach {url}: {e.reason}")
        sys.exit(2)


def step(name, resp, expect, check=None):
    """Print the HTTP status for every step; record pass/fail; stop the journey on failure."""
    ok = resp.status in (expect if isinstance(expect, tuple) else (expect,))
    note = ""
    if ok and check:
        try:
            note = check(resp) or ""
        except AssertionError as exc:
            ok, note = False, f"assertion: {exc}"
    RESULTS.append((name, ok, note))
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] HTTP {resp.status:<3} {name}" + (f"  ({note})" if note else ""))
    if not ok:
        print("       body:", resp.body[:400].decode(errors="replace"))
        summary()
        sys.exit(1)
    return resp


def otp_for(phone10: str) -> str:
    """Read the latest OTP for this number from the backend log (console OTP backend)."""
    needle = re.compile(r"\[AGROVERSE OTP\] \+91" + phone10 + r": (\d{6})")
    for _ in range(10):
        out = subprocess.run(
            shlex.split(OTP_CMD), capture_output=True, text=True, check=False
        ).stdout
        found = needle.findall(out)
        assert len(out) > 0, (
            "OTP log command returned nothing: is the backend container up?"
        )
        if found:
            return found[-1]
        time.sleep(1)
    raise SystemExit(f"no OTP for +91{phone10} in the backend log ({OTP_CMD})")


def register(role, name):
    username = "smoke_" + "".join(random.choices("abcdefghjkmnpqrstuvwxyz", k=8))
    pin = "482915"
    phone = str(random.randint(6, 9)) + "".join(random.choices("0123456789", k=9))
    step(
        f"otp request ({role})",
        call("POST", f"{API}/auth/otp/request/", body={"phone": phone}),
        202,
    )
    r = step(
        f"register {role} (+91{phone})",
        call(
            "POST",
            f"{API}/auth/register/",
            body={
                "phone": phone,
                "otp": otp_for(phone),
                "name": name,
                "role": role,
                "username": username,
                "pin": pin,
            },
        ),
        201,
        lambda x: (
            None
            if x.json()["user"]["role"] == role and x.json()["access"]
            else (_ for _ in ()).throw(AssertionError("no token or wrong role"))
        ),
    )
    step(
        f"sign in with username + PIN ({role})",
        call("POST", f"{API}/auth/pin-login/", body={"username": username, "pin": pin}),
        200,
        lambda x: (
            None
            if x.json()["access"]
            else (_ for _ in ()).throw(AssertionError("no token"))
        ),
    )
    return r.json()["access"]


def summary():
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} steps passed")
    if failed:
        print("FAILED:", ", ".join(failed))


def main() -> int:
    print(f"AGROVERSE smoke journey against {BASE}\n")

    # --- the stack is up -------------------------------------------------------------------
    step(
        "healthz through the proxy",
        call("GET", f"{API}/healthz/"),
        200,
        lambda r: (
            None
            if r.json().get("status") == "ok"
            else (_ for _ in ()).throw(AssertionError(f"body {r.json()}"))
        ),
    )
    spa = step("SPA index loads", call("GET", f"{BASE}/"), 200)
    assert len(spa.body) > 200 and b'id="root"' in spa.body, (
        "index.html is not the SPA shell"
    )

    # --- identities ------------------------------------------------------------------------
    farmer = register("farmer", "Smoke Farmer")
    buyer = register("agri_buyer", "Smoke Buyer")

    # --- listing + photo -------------------------------------------------------------------
    crops = step(
        "crops list", call("GET", f"{API}/market/crops/", token=farmer), 200
    ).json()
    assert len(crops) > 0 and "onion" in {c["code"] for c in crops}, (
        "crop reference data missing"
    )
    listing = step(
        "create listing (draft)",
        call(
            "POST",
            f"{API}/market/listings/",
            token=farmer,
            body={
                "crop": "onion",
                "grade": "A",
                "quantity": "100.000",
                "unit": "quintal",
                "price_per_unit": "1800.00",
                "available_from": time.strftime("%Y-%m-%d"),
                "location": {"type": "Point", "coordinates": [73.79, 19.99]},
                "description": "smoke test listing",
            },
        ),
        201,
    ).json()
    lid = listing["id"]
    step(
        "publish listing",
        call("POST", f"{API}/market/listings/{lid}/publish/", token=farmer),
        200,
    )
    photo = step(
        "upload photo (compressed JPEG)",
        call(
            "POST",
            f"{API}/market/listings/{lid}/photos/",
            token=farmer,
            multipart=({}, ("onion.jpg", "image", "image/jpeg", JPEG)),
        ),
        201,
    ).json()
    signed = step(
        "photo signed-url",
        call(
            "GET",
            f"{API}/market/listings/{lid}/photos/{photo['id']}/signed-url/",
            token=farmer,
        ),
        200,
    ).json()
    got = step(
        "photo bytes via signed url (no auth header)",
        call("GET", BASE + signed["url"]),
        200,
    )
    assert got.body[:3] == b"\xff\xd8\xff", "signed URL did not return the JPEG"
    step(
        "photo with a tampered token is refused",
        call("GET", BASE + signed["url"][:-4] + "xxxx"),
        403,
    )

    # --- offer -> accept -> confirm -> pay -------------------------------------------------
    offer = step(
        "buyer makes an offer",
        call(
            "POST",
            f"{API}/market/offers/",
            token=buyer,
            body={"listing": lid, "quantity": "10.000", "price_per_unit": "1700.00"},
        ),
        201,
    ).json()
    order = step(
        "farmer accepts the offer (creates the order)",
        call("POST", f"{API}/market/offers/{offer['id']}/accept/", token=farmer),
        200,
    ).json()
    oid = order["id"]
    step(
        "farmer confirms the order",
        call("POST", f"{API}/market/orders/{oid}/confirm/", token=farmer),
        200,
        lambda r: (
            None
            if r.json()["status"] == "confirmed"
            else (_ for _ in ()).throw(AssertionError(f"status {r.json()['status']}"))
        ),
    )
    total = order["total_amount"]
    pay = step(
        "buyer declares payment",
        call(
            "POST",
            f"{API}/market/orders/{oid}/payments/",
            token=buyer,
            body={"amount": total, "method": "upi", "upi_reference": "SMOKE-0001"},
        ),
        201,
    ).json()
    step(
        "farmer acknowledges payment",
        call("POST", f"{API}/market/payments/{pay['id']}/acknowledge/", token=farmer),
        200,
    )

    # --- idempotent replay -----------------------------------------------------------------
    key = "smoke-" + uuid.uuid4().hex
    body = {"listing": lid, "quantity": "5.000"}
    first = step(
        "create order with Idempotency-Key (first)",
        call(
            "POST",
            f"{API}/market/orders/",
            token=buyer,
            body=body,
            headers={"Idempotency-Key": key},
        ),
        201,
    )
    assert first.headers.get("Idempotent-Replay") is None, (
        "first request must not be a replay"
    )
    replay = step(
        "replay the same Idempotency-Key",
        call(
            "POST",
            f"{API}/market/orders/",
            token=buyer,
            body=body,
            headers={"Idempotency-Key": key},
        ),
        201,
        lambda r: (
            None
            if r.headers.get("Idempotent-Replay") == "true"
            else (_ for _ in ()).throw(
                AssertionError("missing Idempotent-Replay: true")
            )
        ),
    )
    assert replay.json()["id"] == first.json()["id"], "replay created a second order"

    # --- farmer document + signed URL ------------------------------------------------------
    doc = step(
        "upload farmer document",
        call(
            "POST",
            f"{API}/documents/",
            token=farmer,
            multipart=(
                {"doc_type": "id_proof"},
                ("id.jpg", "file", "image/jpeg", JPEG),
            ),
        ),
        201,
    ).json()
    durl = step(
        "document signed-url (owner)",
        call("GET", f"{API}/documents/{doc['id']}/signed-url/", token=farmer),
        200,
    ).json()
    dl = step("document bytes via signed url", call("GET", BASE + durl["url"]), 200)
    assert dl.body[:3] == b"\xff\xd8\xff", "document download did not return the file"
    step(
        "document download without a token is refused",
        call("GET", f"{API}/documents/download/"),
        403,
    )
    step(
        "document is not served from a guessable media path",
        call("GET", f"{BASE}/media/farmer_documents/"),
        (403, 404),
    )
    step(
        "buyer cannot read the farmer's document",
        call("GET", f"{API}/documents/{doc['id']}/", token=buyer),
        403,
    )
    print(
        "  note: the admin-read AuditLog check needs an admin login; do it by hand (see DEPLOYMENT.md)"
    )

    # --- schemes: presence first, then absence ---------------------------------------------
    sch = step("schemes list", call("GET", f"{API}/schemes/", token=farmer), 200).json()
    codes = {s["code"] for s in sch["results"]}
    assert len(codes) > 0, "no schemes returned: run `manage.py seed_schemes` first"
    assert "pm_kisan" in codes, f"expected verified schemes, got {sorted(codes)}"
    assert "mahadbt_mechanization" not in codes, (
        "MahaDBT (status unknown) must not be listed"
    )
    RESULTS.append(
        ("schemes: others present, MahaDBT absent", True, f"{len(codes)} schemes")
    )
    print(
        f"[PASS] schemes: {len(codes)} listed, pm_kisan present, mahadbt_mechanization absent"
    )

    summary()
    return 0


if __name__ == "__main__":
    sys.exit(main())
