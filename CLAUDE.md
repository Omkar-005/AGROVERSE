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
2. A resource never holds two confirmed bookings over overlapping times (EXCLUDE on `(resource, tstzrange) WHERE status='confirmed' AND exclusive`; API returns 409. `exclusive` is service-set, never client-writable: true for machinery, false for storage, which is limited by capacity under a resource row lock instead).
3. A listing is never in two open sale lots (unique partial index).

## API rules
- State changes are named action endpoints (`POST /orders/{id}/confirm/`), never PATCH on a status field. Serializers reject status writes.
- Permissions in three layers: role on the route; object ownership in `get_queryset`; DB constraint where a wrong answer corrupts data.
- Auth is username + 6-digit PIN. No phone number is used for sign-in, and there is no SMS and no email. A farmer may add an optional contact phone for payments only. Lockout after 5 wrong PINs; a forgotten PIN is reset by a platform admin (temporary PIN, audited). FPOs invite farmers by username.
- Farmer documents are never publicly reachable: signed URLs only. Any admin read of a farmer document writes an `AuditLog` row with a reason code.

## Frontend rules
- All user-facing strings go through i18next (mr / hi / en). No hardcoded English in components.
- Module colours: kisanmandi #2F7D32, khetisadhan #2A6F97, fasalmitra #B4690E, avsheshsetu #0F766E, yojanamitra #6D28D9. Neutrals: ink #1F2937, muted #5B6657, line #D7DBD2, surface #F7F9F5.
- Farmer-facing screens: 44px minimum touch targets, 16px base font, single column under 640px.
- No UI control without a working backend. No hardcoded dashboard numbers; every figure comes from a query.

## Mobile is the primary target, not a breakpoint (standing rule, applies from Phase 3)
Farmers, labour providers and most machinery providers use AGROVERSE on a mid-range Android phone over mobile data, often outdoors. Desktop is the adaptation, not the baseline. Build order for every screen: 360px, then 768, then desktop. A screen is not done until it has been viewed at 360px; never design at desktop width and shrink.
- Touch targets 44px minimum, including icon buttons, chips, table row actions and map pins. No hover-only affordance: every hover state has a tap equivalent.
- Primary actions sit in thumb reach (bottom third), not a top-right corner. Destructive actions sit further away than confirming ones.
- Forms: numeric fields set `inputmode="numeric"` or `"decimal"`; quantity, price and phone fields never open a QWERTY keyboard. Long forms split into steps.
- Sheets over modals. A sheet is dismissible by swipe and by the hardware back button, not only a Close button.
- No data table at 360px: below 640px a table becomes a stacked card list, one record per card, label and value paired. No horizontal scrolling of page content, ever.
- Maps are one-thumb usable: pins at least 44px, pinch-zoom works, and every map view has a list fallback (GPS and tiles fail in the field).
- Photo upload captures from the camera directly and compresses client-side before upload, target under 300KB per image.
- Payload budget: JS + CSS no more than 300KB transferred per screen; fonts no more than 200KB on first load only (cached by the service worker after). Check the bundle after each phase and record it in `docs/TEST_STATUS.md`. If a library pushes past that, do not add it.
- Every mutation is retry-safe with an idempotency key, and every form keeps a local draft, because connections drop mid-submit in the field.
- Marathi and Hindi strings run longer than English: test at 360px in Marathi, not English.
- Verification: the screens x width x language table in `docs/TEST_STATUS.md` is the record. A phase gate is not passed until that phase's screens are viewed at 360px in Marathi. Desktop verification may lag; 360px may not.

## Dependencies
Free and open source, pinned. Nothing needing a vendor account, API key or paid tier — write an interface plus a logging implementation and note it in README. Valkey, not Redis. No MinIO/S3 in dev.

## Working agreements
- Run tests and show real output. Never report something done that has not been run.
- Build modules in phase order (kisanmandi, khetisadhan, fasalmitra, avsheshsetu, yojanamitra). Until a module's phase, it stays an empty scaffold.
- Blockers go in docs/BLOCKERS.md, non-obvious choices in docs/DECISIONS.md, test run state in docs/TEST_STATUS.md.
- Walkthrough screenshots are evidence only when saved: PNG files under `docs/screenshots/<phase>/` with descriptive names (screen, language, width), referenced from the phase record in `docs/TEST_STATUS.md`. Session-only screenshots do not count.
- Git: remote is https://github.com/Omkar-005/AGROVERSE.git, SHA-1 object format (verify with `git rev-parse --show-object-format`). Commit and push to main after every numbered deliverable, message format `phase N: <what>`.

## Test rule: presence before absence (standing)
Every test that asserts "nothing bad is present" (no raw keys on screen, no schema difference, no errors, two sets equal) must FIRST assert that something was present at all: the route rendered at least N characters and a landmark, the dump has more than a floor of lines and tables, both key sets are non-empty. An empty input satisfies every absence check. Prove such a guard once by breaking the thing it watches (throw, render nothing, truncate) and confirming it fails.
