# Decisions

One line each: what was chosen and why.

- Local repo re-initialised as SHA-1 to match the remote's current object format (the remote was recreated as SHA-1 after the first fetch). Remote untouched.
- Phone numbers are Indian mobiles only (`+91` + 10 digits starting 6-9), normalised before storage.
- `Role` is a table (UUID pk, unique `code`), seeded by migration; `User.role` is a PROTECT FK. `self_service` marks the six roles anyone may register as; scheme and platform admins are created by staff.
- OTPs are stored as HMAC-SHA256 (keyed with SECRET_KEY), single use, 5 minute TTL, 5 attempts, 5 requests per hour per phone. The attempt counter commits even on failure (verification raises after its transaction exits).
- JWT access tokens carry a `role` claim for the client's convenience only; the server always reads the role from the database.
- FPO consent: a membership is created by the FPO (invitation, no access), and only the farmer can grant or revoke. Scope is `read` or `manage`. Access is recomputed from the database on every request (no caching), so revocation is immediate. Revoking keeps the row and appends to an append-only `MembershipConsentLog`.
- Visible-but-not-writable returns 403 (read-scope FPO); not-visible returns 404 (other farmers, revoked FPOs), so existence is not leaked.
- Farmer documents are never returned by FPOs even with consent. Files are served only via a signed token (Django `signing`, 120 s TTL, salted); admin reads require a reason code and write an `AuditLog` row at signing time.
- The outbox drain claims `(event, handler)` in a unique `EventDelivery` row inside the same transaction as the handler, so a handler's side effects and its claim commit or roll back together. Events retry up to `OUTBOX_MAX_ATTEMPTS`.
- Module-boundary test also forbids string references (`"kisanmandi.Listing"`, `apps.get_model`, `import_module`) because they are the usual way around an import rule. `core` and `coordination` may not import any module app either.
- Local Python is 3.13; `pyproject.toml` and the Dockerfile pin 3.12. Nothing in the code uses a 3.13-only feature.
- `config.settings.test` exists so tests use a temp dir for private documents, a capturing OTP backend and eager Celery.
- Seed data uses generic names ("Demo Farmer 007") so no real person or company is imitated. Farm coordinates are jittered around public taluka centres in Nashik district.
- Frontend `readOnly` (not `disabled`) is used to lock fields after the OTP is sent, because React Hook Form returns `undefined` for DOM-disabled inputs.
- Django's PostGIS backend itself runs `CREATE EXTENSION IF NOT EXISTS postgis` when it prepares a database. The migration still creates `postgis` and `btree_gist` explicitly, as required, so a database prepared any other way works too.
- `DEFAULT_AUTO_FIELD` is `BigAutoField` (for Django contrib models only). All our models get UUID pks from `BaseModel`.
- kisanmandi invariant 1 is a stored counter `committed_quantity` with `CHECK (committed_quantity <= quantity)`; `available_quantity` is derived. The CHECK is the backstop; confirmation also takes row locks (listings locked in pk order so two orders cannot deadlock) and returns 409 on conflict.
- kisanmandi invariant 3 uses a denormalised `lot_open` flag on `SaleLotContribution` so a unique partial index can see it; the flag is cleared in the same transaction that closes, cancels or orders the lot.
- Offer alternation (buyer on odd rounds, seller on even) is a CHECK on `OfferRevision`, plus `UNIQUE(offer, round)`, so the database refuses two consecutive proposals from one side.
- Match explanations are returned as `{key, params, text}`: clients translate by key; `text` is an English fallback. Server-side prose would otherwise bypass i18n.
- A sale lot can only contain listings of farmers whose consent to the FPO has `manage` scope at the time of contribution. Later revocation does not unpick existing contributions (the lot is the FPO's commitment to a buyer); it blocks any further contribution.
- Listing photos reuse the private storage and a signed, short-lived URL (same mechanism as farmer documents), not a public media path.
- Frontend redesign: the neutral colours in CLAUDE.md (ink, surface) are superseded by the redesign palette in docs/DESIGN.md at the user's request; module colours are unchanged in `tailwind.config.js`.
- Market API is agri-buyer only (`BUYER = agri_buyer`), so industrial buyers get no market screens rather than screens that would 403.
- The offer API returns no unit or listing price, so the Offers screen shows quantity and price without a unit. Not invented.
- Home counts use the `count` of the first page of each list endpoint; "active orders" are the non-final orders on page 1.
- Unit on offers: `OfferSerializer` now returns `unit` (the listing's unit code) next to quantity and price; the Offers screen shows quantity and price with the unit. Tested in `test_offer_api_returns_the_unit_with_quantity_and_price`.
- **Scratch frontend toolchain** (outside the repo, in the session scratchpad): it exists only because this Windows machine's Application Control policy blocks Rolldown's native binding (`node -e "require('@rolldown/binding-win32-x64-msvc')"` fails with "An Application Control policy has blocked this file"), so the pinned Vite 8 / Vitest 5 cannot run here at all. The project itself installs and typechecks with its own pins (`cd frontend && npm install && npx tsc --noEmit` pass); `vitest` and `vite build` of `frontend/` are **unverified on this machine** and must be run under Docker or any machine without that policy. The scratch toolchain is allowed to be used for exactly one thing: building and running the *same `frontend/src`* with Vite 6 / Vitest 3 / TypeScript 5 as a stand-in, to catch logic and layout bugs. Its results are never reported as results for the pinned toolchain. It is not part of the product and not shipped.
