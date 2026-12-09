# AGROVERSE — architecture rules (read before changing anything)

One platform, five modules, one shared coordination layer, one database. Django 5 + React modular monolith.
Modules: `kisanmandi`, `khetisadhan`, `fasalmitra`, `avsheshsetu`, `yojanamitra`.
Shared: `core` (identity, farms, FPOs, documents, audit), `coordination` (outbox, dispatcher, service registry, scoring, geo).

## Module boundaries
- A module app NEVER imports another module app's models. Cross-module reads go through that module's `services.py`; cross-module writes go through the coordination outbox (`CoordinationEvent`).
- `backend/tests/test_boundaries.py` walks the import graph and fails the build on violation. Never weaken it to make a change pass.
- Modules may import `core` and `coordination`. `core` and `coordination` never import a module app.

## Data rules
- UUID primary key on every model.
- Money: `DECIMAL(12,2)`. Quantities: `DECIMAL(12,3)` with a unit FK. Never floats for either.
- Locations: PostGIS `geography(Point, 4326)`. Farm boundaries: optional `Polygon`.
- Seeded records carry `is_demo_data=True`; the API exposes the field. Demo data must never look real.
- Never invent government scheme data.

## Invariants — enforced in PostgreSQL, never only in app code
Each has a test that attempts the violation concurrently and expects `IntegrityError`.
1. A produce listing is never committed beyond its quantity (row lock on confirm + CHECK constraint; available quantity is derived).
2. A resource never holds two confirmed bookings over overlapping times (EXCLUDE on `(resource, tstzrange) WHERE status='confirmed'`; API returns 409).
3. A listing is never in two open sale lots (unique partial index).

## API rules
- State changes are named action endpoints (`POST /orders/{id}/confirm/`), never PATCH on a status field. Serializers reject status writes.
- Permissions in three layers: role on the route; object ownership in `get_queryset`; DB constraint where a wrong answer corrupts data.
- Auth is phone + OTP, not email. The OTP backend writes to the console in dev.
- Farmer documents are never publicly reachable: signed URLs only. Any admin read of a farmer document writes an `AuditLog` row with a reason code.

## Frontend rules
- All user-facing strings go through i18next (mr / hi / en). No hardcoded English in components.
- Module colours: kisanmandi #2F7D32, khetisadhan #2A6F97, fasalmitra #B4690E, avsheshsetu #0F766E, yojanamitra #6D28D9. Neutrals: ink #1F2937, muted #5B6657, line #D7DBD2, surface #F7F9F5.
- Farmer-facing screens: 44px minimum touch targets, 16px base font, single column under 640px.
- No UI control without a working backend. No hardcoded dashboard numbers; every figure comes from a query.

## Dependencies
Free and open source, pinned. Nothing needing a vendor account, API key or paid tier — write an interface plus a logging implementation and note it in README. Valkey, not Redis. No MinIO/S3 in dev.

## Working agreements
- Run tests and show real output. Never report something done that has not been run.
- Build modules in phase order (kisanmandi, khetisadhan, fasalmitra, avsheshsetu, yojanamitra). Until a module's phase, it stays an empty scaffold.
- Blockers go in docs/BLOCKERS.md, non-obvious choices in docs/DECISIONS.md, test run state in docs/TEST_STATUS.md.
- Git: remote is https://github.com/Omkar-005/AGROVERSE.git, SHA-1 object format (verify with `git rev-parse --show-object-format`). Commit and push to main after every numbered deliverable, message format `phase N: <what>`.
