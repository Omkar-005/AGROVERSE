# Blockers

Last reviewed 2026-12-13. Anything listed as resolved names the evidence that resolved it.

## Open

### 1. Scheme coverage is partial, and says so in the UI
Six schemes are seeded with citations and read dates (SCHEME_SOURCES.md). These are **not** seeded, and
the Schemes screen tells the farmer so rather than implying the list is complete:
KCC, Soil Health Card, MIDH, AIF, FPO scheme, PKVY, Namo Shetkari, Saur Krishi Pump, Vyaj Savlat,
Falbag Lagvad, Apghat Suraksha, PoCRA (moved to dbt-ndksp.mahapocra.gov.in, not read), and Crop Residue
Management as a scheme of its own (residue equipment is reachable through SMAM 4.1(a) in the meantime).

### 2. Numbers read by eye from a PDF want a second reader
PMFBY's figures (2.0%, 1.5%, 5%; 15 July / 15 Dec / 15 Feb; 50:50 and 90:10; 25% and 30%) were read by
hand in a PDF viewer because the mirror refuses automated fetches (403) and the canonical Department host
was unreachable. One transcription error here puts a wrong premium in front of a farmer. The premium rule
itself was re-read on 2026-12-11 and corrected: the rate is "X% of sum insured **or the actuarial rate,
whichever is less**", not flat, cross-checked to PIB 1738233.

### 3. Known-unknowns that stay UNKNOWN by design, not by omission
These are not gaps to paper over; the three-valued eligibility engine reports them to the farmer as
"we do not know" with the reason.
- Whether the PM-KISAN exclusion list was amended after 29.03.2020.
- PM-KUSUM: no end date, per-farmer limits, Maharashtra State share or application route in the releases read.
- PMFBY: Maharashtra's notified crops, cut-off dates, sum insured per hectare and insurer for the season.
- MahaDBT mechanization: subsidy percentages are not published on the state pages; the state "GR" link
  serves the superseded central SMAM 2018-19 guideline. Status "unknown" keeps the scheme out of all
  three display groups until resolved.
- SMAM / PDMC: the numeric small-and-marginal threshold is not in the extracted guideline text. The rule
  is null rather than assuming 2 ha.

### 4. OpenStreetMap tiles before any real launch
Leaflet draws from openstreetmap.org directly, with no key, which keeps the no-vendor-account rule. OSM's
usage policy discourages production traffic. Self-host tiles before this serves real farmers.

### 5. Voice assistant is not built
Three presentation slides show a voice assistant. No code exists for it. Do not claim it in the
submission; building it needs a speech provider decision (offline Vosk vs a hosted service) first.

### 6. `industrial_buyer` has no function yet
No API serves the role: the market API is agri_buyer only and the residue API is farmer only. It was
withdrawn from self-service registration (migration `core/0009`, `self_service=False`) so a new user
cannot land in a dead end. The role and its two seeded demo accounts remain. See DECISIONS.md.

### 7. `scripts/smoke_prod.py` has never been run
Written on a machine without Docker, so neither the script nor the production stack it targets
(`docker-compose.prod.yml`, nginx) has been exercised end to end by it. Run `make smoke` against
a healthy prod stack and record the output in TEST_STATUS.md. Expect to fix the script, not just the
stack. Not covered by it: the admin-read `AuditLog` row (needs an admin login; see DEPLOYMENT.md),
and the machinery double-booking 409.

### 8. Pillow was missing from requirements.txt
`ListingPhotoSerializer` uses `ImageField`, which imports Pillow, but Pillow was not a dependency,
so listing photo upload would have failed on any fresh install (Docker included). Added
`Pillow==12.3.0`. No test uploads a listing photo; one should be added where PostGIS is available.
Unverified: the Docker image build with the new wheel.

## Resolved

### Every invariant now executes against real PostgreSQL, PostGIS and btree_gist
Previously open as three separate blockers: no Docker on the dev machine, a Windows Application Control
policy that refused to load unsigned native code (`postgis-3.dll`, `btree_gist.dll`, `psycopg-binary`'s
`.pyd`, Rolldown's `.node`), and unverified spatial SQL. That policy is a security control, so nothing was
copied, re-signed, recompiled or downloaded around it.

Resolved by moving the proof off that machine. The full suite runs on a real PostGIS instance, and CI
proves it on every push with six jobs:

| Job | What it would catch |
|---|---|
| full backend suite on PostGIS (no skips allowed) | a test quietly skipping instead of running |
| mutation check - dropping the EXCLUDE constraint must fail the gate tests | a double-booking test that passes without the constraint |
| mutation check - without beat the batch must NOT appear | an outbox test that passes without the dispatcher |
| automatic outbox drain by Celery beat (no manual drain) | a drain that only works when prodded by hand |
| production - settings hardening and the real stack boots | dev settings or a dev key reaching production |
| frontend - typecheck, tests, build and the bundle budget | a screen going over the 300KB payload budget |

State on 2026-12-13: **269 backend passed, 0 skipped**; 284 frontend passed; all six CI jobs green.
`ST_DWithin` / `ST_Distance` in `coordination.geo.within_km` and the GIST indexes Django creates on
geography columns execute for real, so blocker 3 ("spatial SQL is unverified") no longer holds.

The Supabase workaround is abandoned and no longer needed; it required an account, which the dependency
rule rules out anyway.

### Handbook defects D1 to D5 (phase 7)
- D1 unknown/closed/stale schemes were shown: `schemes_queryset` now filters (20498a1).
- D2 KisanMandi mutations were not retry-safe: `@idempotent` plus one client key per intent (1860f88).
- D3/D4 untranslated error codes and English field errors: `_codes` map, `serverValidation.*` (41dbb92).
- D5 no upload screens, camera capture or compression: `/documents`, Photos sheet (4410dfc).
  Marathi/Hindi strings added in these fixes are unreviewed; no real-phone camera test yet.

### PM-KISAN exclusion list
Read from the scheme's own Operational Guidelines (revised as on 29.03.2020), cross-checked against PIB
1575610 and FAQ page 1. See SCHEME_SOURCES.md section 4. The size classes are cited to PIB PRID 2085181.

## Deliberate: interfaces, not vendor integrations
Not blockers. The dependency rule forbids anything needing a vendor account, API key or paid tier, so each
of these is an interface plus a working local implementation.

- **SMS / OTP delivery** — `core.otp.OTPBackend`; the console backend prints the code. No SMS provider wired.
- **Push notifications** — in-app `Notification` always; optional self-hosted ntfy via `NTFY_BASE_URL`.
- **Payments** — no gateway. `PaymentRecord` holds a UPI reference the two parties type in, and the seller
  acknowledges receipt. The DB refuses any declaration taking the total above the order amount.
- **Celery broker** — Valkey is wire-compatible with Redis, so Celery uses a `redis://` URL with the
  BSD-licensed `redis` client. No Redis server and no vendor account involved.
