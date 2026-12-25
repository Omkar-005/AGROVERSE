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
- **Vite 6 + WASM overrides in `frontend/package.json`** (replaces the earlier Vite 8 pins and the scratch toolchain): Application Control on the development machine blocks native `.node`/DLL addons, so Rolldown (Vite 8) and Rollup's native binary (Vite 6) both fail with `ERR_DLOPEN_FAILED`. We pin Vite 6.4.6 / Vitest 3.2.7 / plugin-react 4.7.0 (Vite 8 gave us nothing we use) and add `overrides`: `rollup -> @rollup/wasm-node@4.70.1`, `esbuild -> esbuild-wasm@0.24.2`. These are a real dependency that every teammate, CI run and Docker build inherits. They exist only because of that policy, **not** as a performance choice (WASM is slower; an SPA build is seconds either way). Result on this machine: `npm install`, `tsc --noEmit`, `vitest run` (33 pass) and `vite build` all run natively from `frontend/`; there is no second environment. **Removal trigger:** once a machine without that policy is available, try a build with the overrides removed and record the result in TEST_STATUS.md; if it passes, drop them.

- **Payments: instalments allowed, never above the total.** Farmers are paid in instalments, so several `PaymentRecord`s may exist against one order while the declared sum is below the total. A declaration that would exceed the total is refused with 409 and a message giving declared and remaining. The check runs under `SELECT ... FOR UPDATE` on the order (a sum cannot be a CHECK constraint), proven by a concurrent test. `amount_declared` / `amount_remaining` come from the server so React never recomputes the rule.
- **Phase 4: labour is a khetisadhan resource kind, not a new module.** There is no labour model in the plan; the `labour_provider` role exists, so khetisadhan gets `ResourceCategory.kind='labour'` (seeded `harvest_labour`) and labour providers use the same resource/booking API (exclusive time slots like machinery). A labour provider can only create labour categories, machinery/storage providers only theirs (serializer check). Crew size and per-head pricing are not modelled.
- **Phase 4: "flag for re-confirmation" lives on `Booking`** (`needs_reconfirmation`, `reconfirmation_reason`), set only through `khetisadhan.services.flag_for_reconfirmation`; nothing in fasalmitra writes to a khetisadhan table. Times and status are never touched by the flag. The provider's `reconfirm` action (or an explicit approve) clears it; either side can cancel; a flagged booking cannot be completed. Only the plan owner's own live (requested/confirmed) bookings are flagged. fasalmitra stores plain-UUID links (`PlanBooking.booking_id`, `SaleCommitment.order_id`), no foreign keys across modules.
- **Phase 4: order.confirmed handler** (`fasalmitra.handlers`, registered in `AppConfig.ready`, idempotent): reads what the order obliges each farmer through `kisanmandi.services.order_supply`, puts a `SaleCommitment` on the farmer's active plan for that crop (creating one from the listing's harvest date if there is none), and snapshots free harvester/thresher machinery from `khetisadhan.services.available_machinery` (nearest first with PostGIS).
- **Phase 4: crop plans appear as a tab inside the Equipment section** for farmers (route `/plans`, nav match `/plans`), to keep the bottom nav at six items at 360px.
- **Fonts (replaces `@fontsource/mukta`):** self-hosted subsets in `frontend/public/fonts` (Mukta, SIL OFL; licence copied alongside). Weights 400 and 600 only. Regenerate from the fontsource 5.3.1 files with `python -m fontTools.subset <latin file> --unicodes="U+0020-007E,U+00A0,U+00B7,U+2013,U+2014,U+2018,U+2019,U+201C,U+201D,U+2022,U+2026,U+20B9" --flavor=woff2 --layout-features='*'` for Latin and `--unicodes='*' --glyphs='*' --layout-features='*' --no-hinting --flavor=woff2` for Devanagari (needs `fonttools` + `brotli`, not project dependencies). The service worker caches fonts only, never app code.
- **Phase 3: `Booking.exclusive` flag** (approved; CLAUDE.md invariant 2 now states `AND exclusive`; service-set only, proven by a test that sends `exclusive`/`status` in the request). CLAUDE.md says EXCLUDE on `(resource, tstzrange) WHERE status='confirmed'`. Storage rooms legitimately hold several confirmed bookings at once (limited by capacity), so the constraint is `WHERE status='confirmed' AND exclusive`; machinery bookings are always `exclusive=True`, storage `False` (set by the service, never by the client). Storage is instead limited by capacity: the peak concurrent confirmed quantity in the requested period plus the new quantity must not exceed `capacity_quantity`, checked under `SELECT ... FOR UPDATE` on the resource row (a sum over time cannot be a CHECK; proven by a concurrent test).
- **Phase 3: availability windows.** A resource with no windows is bookable at any time; once it has windows a booking must fit inside one. Chosen so a new provider is not invisible before filling a calendar.
- **Phase 3: ranges are half-open `[start, end)`**, so back-to-back bookings do not conflict.
- **Phase 3: idempotency keys live in `core`** (`IdempotencyRecord`, `core/idempotency.py`, `Idempotency-Key` header, scoped to user + path). The key row is inserted in the same transaction as the work; errors roll it back so a corrected retry can reuse the key. Applied to booking and resource creation; the other module endpoints (Phase 2) are not yet covered: follow-up.
- **Phase 3: no payment in khetisadhan.** Booking shows an estimated total (machinery: rate x duration); the provider is paid directly, stated in the UI. No payment records invented.
- **Phase 3: Sheet back button and swipe.** A sheet pushes a history entry so the hardware Back closes it; a drag handle (touch, 44px) dismisses by swiping down 90 px. Applies to every sheet in the app. Not yet exercised on a real touch device: only built and typechecked.
- **Phase 3: geographic search needs PostGIS.** `lat`/`lng`/`radius_km` use `coordination.geo.within_km` (ST_DWithin, distance annotated). Without a location the list is name-ordered and everything else works.
- **`seed_market` lives in kisanmandi, not `seed_demo`:** `core` must not import a module app, and the lot/listing models are kisanmandi's.

## Phase 5 prerequisites and gate
- **Labour crews** reuse the storage capacity path: capacity = crew size (unit `head`), booking asks for N heads, non-exclusive, row-locked. Rate unit `head_day` (per worker per day); harvesters stay per hour.
- **Attendance** lives in fasalmitra (`AttendanceRecord`, keyed by khetisadhan booking id); recorded by the farmer or an FPO with MANAGE consent; shown as person-days on the plan.
- **Harvest operation** lives in fasalmitra (`HarvestOperation` + per-farm rows) and emits `harvest.completed`. avsheshsetu consumes it, snapshots farms (id + name at harvest) and never imports fasalmitra models; only `fasalmitra.services.operation_summary` and `khetisadhan.services.available_machinery` are called.
- **No invented residue ratio**: the farmer declares the residue quantity.
- **Nav**: farmer bottom nav is Home, Market, Work (equipment, labour, crop plans), Residue; Schemes joins in Phase 6 (no control without a backend). Orders moved under Market; Farms/Profile reached from Home and a header profile button. Labels: Work = en "Work", mr "शेतकाम", hi "खेती-काम" (needs native-speaker review).
- Leaflet pins are a 44x44 divIcon.

## Phase 6 spec: scheme recommendations (user directive, binding)
- The screen shows EVERY scheme in the registry whose rules the profile satisfies. No top-N cap, no ranking cutoff, no "best match".
- Three groups, in this order:
  1. **Potentially eligible**: every testable rule passes. Show benefit, deadline (if published), required documents, official application link, source URL, verification date. Heading carries the count ("You may be eligible for N schemes").
  2. **More information required**: passes what it can, a field is missing. Name the missing field in plain language and deep-link to the profile field that fills it; show what the scheme is worth.
  3. **Not eligible**: collapsed by default. Show the failed rule and the numeric gap ("landholding 2.4 ha, scheme limit 2 ha").
- Sort inside each group by published benefit value, then deadline. Never an opaque score.
- Recompute on profile change; notify when an edit opens new schemes ("Adding your irrigation details made you eligible for 2 more schemes").
- Coverage line under the list: "N schemes covered, Maharashtra and central, last updated <date>", linking to myscheme.gov.in. Never imply full India coverage.
- Unverified and stale schemes never appear in any group.
- Constraint from CLAUDE.md still applies: scheme data is never invented. The registry needs real, sourced records (source URL + verification date); where I cannot source one it goes in docs/BLOCKERS.md and the scheme is not seeded.
- Rule evaluation must be tri-state (pass / fail / unknown) so "missing field" is distinct from "fails".

## Phase 6 data decisions (user, 2026-12-10)
- **Size classes** (operational holdings, Agriculture Census 2015-16): marginal below 1.00 ha; small 1.00 to 2.00; semi-medium 2.00 to 4.00; medium 4.00 to 10.00; large 10.00 ha and above. Source (read by me in a browser on 2026-12-10; the fetch layer got HTTP 403 from PIB): Press Information Bureau, Ministry of Agriculture & Farmers Welfare, "Categorisation of Farmers under Kisan Samman Pension Scheme", 17 Dec 2024, https://www.pib.gov.in/PressReleasePage.aspx?PRID=2085181 . Same table in PIB "Categorisation of Farmers", 5 Feb 2019, PRID=1562687. Lok Sabha AU1123 carries the same table; eparlib.sansad.in refuses connections from the build machine. PIB defines operational holding as all land used wholly or partly for agricultural production and operated as one technical unit, without regard to title. "Small and marginal" = below 2.00 ha.
- **Operational holding vs owned area (load-bearing)**: the thresholds are on OPERATIONAL holding (owned + leased in - leased out); the profile stores OWNED area. So YojanaMitra must never return a hard FAIL on a size test from owned area alone: at or above 2.00 ha owned returns UNKNOWN with the message "operational holding needed - owned area is not the same test". Below 2.00 ha owned may PASS (rule comment: leasing in can only raise operational area; leasing out is the exception and is covered by asking for operational_area). Add an optional `operational_area` to the profile; when present it replaces owned area and the result can be a real pass or fail. To implement with the Phase 6 rules engine.
- **Dates**: `last_verified_at` = the date we checked the source. `policy_date` = the guideline document's own revision date (not the website footer's "Last Update on"; record the footer date separately if wanted). Staleness is judged on the policy date.
- **MahaDBT** stays out of recommendations; it is listed in the browsable directory as "application window closed, reopening date not published".
- **Dead-portal sourcing order** (no TLS bypass, no scraping): (a) PIB releases at pib.gov.in; (b) parliamentary answers at eparlib.sansad.in; (c) the issuing department's own PDF on a state/university mirror, cited by title, department and date, with the mirror URL and a note that the canonical host was unreachable. PMFBY: prefer "Operational Guidelines 2023, effective from Kharif 2023" (DA&FW); mirror https://www.icicilombard.com/docs/default-source/default-document-library/prospectus-cum-operational-guidelines.pdf ; 2020 revamped guidelines mirror https://www.tnhorticulture.tn.gov.in/uploads/guideline1653630889Revamped%20Operational%20Guidelines_17th%20August%202020.pdf . PM-KISAN and PM-KUSUM: PIB and eparlib, not their portals.
- Coverage stays at 3 until sourced; do not pad.

## Money (answers to the 9,333.33 question, 2026-12-10)
- **Column types.** Every money column is `DecimalField(max_digits=12, decimal_places=2)`, i.e. `NUMERIC(12,2)`: `Resource.rate`, `Booking.total_price`, `Listing/Offer/Requirement/... price_per_unit`, `Order.total_amount`, `OrderLine.line_total`, `PaymentRecord.amount`. There is no FLOAT or DOUBLE PRECISION money column, so no migration was needed. `tests/test_money.py::test_every_money_column_is_numeric_12_2...` now asserts this against the model definitions AND `information_schema.columns` (`numeric`, 12, 2), so a future float column fails the build. The only floats in the code are scores and distances (`FloatField` serializers for match score/distance_km) and coordinates, none of them money.
- **Where the division happens.** One place: `khetisadhan.services.price_for`. Crews are `rate x heads x seconds / 86400` (machinery `rate x seconds / 3600|86400`). It is computed in `Decimal` (no float) and rounded exactly once, at that function's return, to whole paise (`ROUND_HALF_UP`), via `core.money.money`. The rounded value is what is stored in `Booking.total_price`, returned by the API and displayed. The UI never recomputes or re-rounds it (the booking sheet shows the rate and quantity, the server's total comes back after request).
- **Why 9,333.33.** 400 per head-day x 10 heads x 56 hours / 24 = 9333.3333..., stored as 9333.33. The repeating decimal appeared only before rounding; nothing repeating is stored or charged.
- **Instalment check.** `kisanmandi.services.declare_payment` compares `declared_total + amount` against the STORED `Order.total_amount`, both `Decimal`, exactly (`>`), under `SELECT FOR UPDATE` on the order row. No float, no epsilon. A payment that would exceed the total is refused with 409 `payment_exceeds_total` (and the exact total is allowed). Known gap: this guard is a row lock plus application check, not a database constraint; a DB-level guard (trigger or deferred constraint over the payments sum) is not in place. Recorded rather than ignored.
- **Bookings have no payment ledger.** Payments exist only on kisanmandi orders. A crew booking's total is stored and shown, but nothing records instalments against it yet. The new test pays a crew total's amount through an order to prove the rule the future booking ledger must keep.
- **Splitting a total.** `core.money.split_amount(total, parts)`: every part but the last is `floor(total / parts)` to the paisa; the last part takes the remainder, so the parts sum to the total exactly. Tested with totals that do not divide (100.00 -> 33.33, 33.33, 33.34; 45.83 -> 15.27, 15.27, 15.29), plus a mutation check (equal parts) that fails four tests.
- **Shared helper.** `core.money` owns `MONEY` and `money()`; kisanmandi and khetisadhan import it (previously kisanmandi defined it and khetisadhan quantised inline).
- Regression test: crew rate 100.00 x 11 heads x 1 h = 45.8333... stored as 45.83, paid in three instalments 15.27 + 15.27 + 15.29 = 45.83 exactly, a fourth 0.01 is refused with 409.

## Sheets that branch their payload (audit, after the crew-booking bug)
- Found two: `BookingSheet` (machinery sends no quantity; storage and crew send quantity) and the add-resource `ResourceSheet` in `MyResourcesPage` (machinery: rate unit only; storage: capacity in tonne; crew: capacity in head, rate unit forced to head_day). Both now have jsdom tests that render the real sheet, press the real buttons and assert the request body for every kind (`BookingSheet.test.tsx`, `ResourceSheet.test.tsx`), each mutation-checked (the original bug fails the booking test; sending `tonne` for crews fails the resource test).
- Checked and not branching on kind or module: the attendance and harvest-completion sheets, residue declare sheet, availability sheet, plan create / change-date / attach sheets, listing and order sheets. They send one shape.
- Role-based branching exists only in navigation and visibility (`roles.ts`, Home), covered by `roles.test.ts`.
- Test tooling added (dev only, pinned, free): jsdom 26.1.0, @testing-library/react 16.3.0, @testing-library/dom 10.4.0, @testing-library/user-event 14.6.1. No effect on the production bundle.

## Phase 6 nav note
When Schemes joins, the farmer bar goes from four tabs (86 px each at 360 px) to five (about 69 px). Check each Marathi and Hindi label fits on one line at that width BEFORE building the screen, not after.

## Extension test
`test_postgis_and_btree_gist_created_by_migration` skips with "requires PostGIS and btree_gist - see VERIFY_ON_DOCKER.md step 2" only on the local shim engine. On the real PostGIS engine (Docker) it asserts, so a migration that forgot the extensions still fails there instead of being skipped silently.

## Billing unit (2026-12-11)
- **Rule: bill in the unit the resource is priced in, rounded UP.** A per-day rate and a per-worker-per-day rate bill whole days (ceiling); a per-hour rate bills whole hours (ceiling). A 56-hour crew booking at 400 per worker-day for 10 workers bills 3 days: 400 x 10 x 3 = 12,000.00. Justification: a farmer books a crew expecting whole days, and a per-day rate times a fractional duration is what produced the repeating decimal (2.333 days); with whole units the total is exact arithmetic the farmer can check by hand.
- **Where it lives.** `Resource.rate_unit` (hour / day / head_day) is the stored billing unit; it is not duplicated into a second column, so the two can never disagree. The booking snapshots what it was billed on (`Booking.billed_units`, `Booking.billing_unit`) so a later change to the resource cannot rewrite history. One function, `khetisadhan.services.billing_quote`, computes it (rounded once, via `core.money.money`); `price_for` and the booking charge both use it.
- **Shown before the farmer confirms.** `POST /equipment/resources/{id}/quote/` returns units, hours, heads, rate and total from that same function; the booking sheet's review step shows "3 days (56 hours rounded up)" and "₹400 x 10 workers x 3 days = ₹12,000.00". The UI displays the server's figures; it does not recompute them.
- `split_amount` and half-up rounding are unchanged: a per-head rate with a per-instalment split can still divide unevenly (rate 33.34 split three ways is 11.11 + 11.11 + 11.12).

## One payment ledger for orders and bookings (2026-12-11)
- **Tables (core).** `Payable` (kind order|booking, `total_amount` NUMERIC(12,2), `amount_paid` NUMERIC(12,2)) and `Payment` (payable FK, amount, method, UPI reference, declared_by, acknowledged_*). An `Order` and a `Booking` each point at their Payable (one-to-one, created when the first payment is declared). `kisanmandi.PaymentRecord` was removed; its rows are copied across by migration `kisanmandi 0003`.
- **Invariant in PostgreSQL.** `amount_paid` is never written by application code: trigger `core_payment_sync_paid` (core 0006) adjusts it on insert, update and delete of a payment row, by delta (`amount_paid + NEW.amount`, `- OLD.amount`) rather than a fresh `SUM`, because under READ COMMITTED a concurrent writer that re-reads after a lock wait would otherwise miss the other's row. CHECK `payable_not_overpaid` (amount_paid <= total_amount) then rejects any change that overpays, from any code path. Also `payable_total_nonneg`, `payable_paid_nonneg`, payment amount > 0, UPI needs a reference.
- **Kept on top.** The order/booking row lock and the service check stay: they give the clean 409 `payment_exceeds_total` with `declared` and `remaining`. The constraint is the backstop.
- **Who may do what stays in each module.** Order: buyer pays, seller side acknowledges (`party_of`). Booking: the requester pays once the booking is confirmed or completed; the resource owner acknowledges. Core owns only arithmetic and locking.
- **Totals follow their owner.** `_recompute_total` syncs the payable total; lowering a total below what is already declared is refused by the CHECK.
- **Tests.** `tests/test_money.py`: crew booking paid in three instalments through the real booking endpoints (33.34 -> 11.11, 11.11, 11.12), exact close, a fourth 0.01 refused 409, provider acknowledges; raw SQL insert that bypasses the service layer is rejected by the database for a booking and for an order; trigger keeps `amount_paid` equal to the rows on update and delete. Mutation check: removing the trigger fails four of them. The shim is real PostgreSQL 16, so triggers run locally; step 11 in VERIFY_ON_DOCKER.md re-runs them on the real PostGIS image.
- **Not built (deliberate).** No payment gateway. No acknowledge button for the provider in the app yet (the endpoint exists: `POST /equipment/bookings/{id}/acknowledge-payment/`); the requester's declare sheet is the shared one.
- Earlier statement withdrawn: until this change, the crew instalment test verified only the ORDER path. The crew-booking path is verified by `test_a_crew_booking_is_paid_in_three_instalments_that_close_it_exactly`.

## Billed amounts are immutable; amount_paid is trigger-maintained (2026-12-11)
- **A billed total is never rewritten.** When the billing rule changed (fractional days to whole units), bookings already priced kept their original `total_price`. This is deliberate, not an oversight: a total is what two people agreed to and may already have money recorded against it, so a rule change applies only to bookings made after it. The booking's own `billed_units` / `billing_unit` snapshot records which rule priced it (bookings from before the rule have them empty). Consequence: old screenshots and old dev rows can show totals the current rule cannot produce (for example 9,333.33 for a 56-hour crew booking); `docs/screenshots/phase5/README.md` says so.
- **`amount_paid` is trigger-maintained; never write it directly.** The payment trigger (core 0006) is correct only while it is the sole writer. Database-level guard (core 0007): a `BEFORE INSERT OR UPDATE` trigger on `core_payable` refuses any insert with `amount_paid <> 0` and any UPDATE that changes `amount_paid` unless it runs inside another trigger (`pg_trigger_depth() >= 2`, i.e. the payment trigger's own update). So a raw SQL fix, an ORM `update()`, a bulk backfill, and a stale object saved back over a newer value are all refused with an IntegrityError. Column comment says the same. Tested in `tests/test_money.py` (SQL, ORM update, stale save, insert with non-zero). A legitimate data repair must go through `core_payment` rows.
- **Migration proof for the ledger move** (all three done): `makemigrations --check --dry-run` reports no changes; a fresh empty database migrated from zero has a schema identical to the forward-migrated dev database (3,389 lines of `pg_dump --schema-only`, empty diff, both dumps checked non-empty first); `tests/test_ledger_migration.py` steps the real schema back to before the move, writes legacy `PaymentRecord` rows, migrates forward and checks every row (same id, order, amount, method, reference, acknowledgement, timestamp) plus recomputed `amount_paid` and no ledger for an order with no payments. Mutation-checked: dropping a row fails it; duplicating rows is refused by the overpayment CHECK mid-migration.
- **Acknowledge endpoint** (`POST /equipment/bookings/{id}/acknowledge-payment/`) has no button yet, so it carries the full three-layer test (`test_acknowledge_*` in `tests/test_money.py`): role on the route (anonymous and a non-farmer/provider role refused), ownership in `get_queryset` (another provider or farmer gets 404), the requester who can see the booking gets 403, a payment id from another booking or a made-up id gets 400 `payment_not_found`, the right provider succeeds once and repeating changes nothing. Mutation-checked: removing the owner check fails a test.

## 2026-12-11: database integrity is proven in CI, not on this machine
The Windows Application Control policy blocks native extension DLLs here (btree_gist, PostGIS, and earlier Rolldown/Rollup binaries), so no local route is attempted. The `db-integrity` workflow uses a throwaway `postgis/postgis:16-3.4` service container and holds no secret (the password exists only inside the job). `REQUIRE_NO_SKIPS=1` makes `skip_unless` in `tests/conftest.py` fall through so a missing capability fails. Mutation jobs (drop the EXCLUDE constraint; run the worker without beat) must fail for the proof to be believed. The local skips remain for the shim only.

## 2026-12-11: PMFBY farmer premium is a minimum of two values
Table 1 of the Operational Guidelines gives the farmer's premium as "X% of SI or Actuarial rate, whichever is less". The rules engine models `min(cap% x SI, actuarial rate x SI)`. Because the season's actuarial rate and the State-notified sum insured are not known, the computed farmer premium is UNKNOWN with the note "capped at X% of sum insured; actual rate depends on the season's actuarial rate". Only the cap percentage may be shown; a rupee premium is never displayed as fact.

## 2026-12-11: PM-KISAN exclusion checks and the profile
Exclusions are transcribed from the scheme's Operational Guidelines (SCHEME_SOURCES.md section 4). Each check needs a farmer-profile field (listed there). A field that has not been asked stays UNKNOWN, never pass; an answered "no" is a PASS labelled "self-declared" (guidelines 4.2 rely on self-declaration). PM-KISAN is recorded as central sector, 100% Government of India funded; the "centrally sponsored" wording in PIB 2330414 is treated as an error in that release.

## 2026-12-11: Phase 6 eligibility engine

### Owned area never decides a size test (this CORRECTS an earlier decision here)
An earlier note said a farmer with owned area below the threshold "may pass the size test, since
leasing in can only raise operational area". That reasoning is backwards and the rule built from it
would have been wrong. Operational holding = owned + leased in - leased out, so owned area is the
wrong quantity in **both** directions: leasing out can put an owner of 3 ha below a threshold, and
leasing in can put an owner of 1 ha above it. `rules.operational_area_below` therefore returns
UNKNOWN whenever only owned area is known, in either direction, and asks for the operational
figure. `FarmerProfile.operational_area` (core migration 0008) is the optional field that supplies
it. Tested at 0.5, 4.9 and 12.0 ha owned against a 5.0 ha threshold: all three UNKNOWN. Mutation
check: making the rule fall back to owned area fails two tests.

### Four summaries, and why MORE_INFO_NEEDED outranks ACTION_NEEDED
Rules answer PASS / FAIL / UNKNOWN. A FAIL is split by `remediable`, because "a family member pays
income tax" and "e-KYC is not done yet" are different sentences to a farmer. The combination is
pessimistic and ordered: any non-remediable FAIL gives NOT_ELIGIBLE (one real exclusion settles it);
otherwise any UNKNOWN gives MORE_INFO_NEEDED; otherwise any remediable FAIL gives ACTION_NEEDED;
only all-PASS gives LIKELY_ELIGIBLE_SELF_DECLARED. MORE_INFO_NEEDED deliberately ranks above
ACTION_NEEDED: sending a farmer to complete e-KYC before we know whether an exclusion applies is
work that may be wasted. A scheme with no seeded rules reports MORE_INFO_NEEDED, never a pass.

### The word "eligible" is never used, and the recovery warning is part of the result
Guidelines 4.2 let States certify on self-declaration and make an incorrect declaration recoverable
from the farmer with penal action, and PM-KISAN has recovered money from ineligible beneficiaries.
So the best this platform says is "you look eligible, by your own answers", and
`schemes.warning.self_declared_recovery` is attached to that result and rendered beside it, not in
small print: "Your answers are not verified. The State checks them. If an answer is wrong, money
already paid to you can be recovered later." A test asserts the warning is always present on that
summary.

### Questions are scoped to the family, because the clause is
4.1(b) excludes a family in which ONE OR MORE MEMBERS falls in a category, and section 3 defines the
family as husband, wife and minor children. A question asking only about the person answering gets a
truthful "no" from a farmer whose spouse pays income tax - a wrong PASS, with recovery against them
later. Every 4.1(b)/(c) question carries `family_scoped=True`, its wording names the family in all
three languages, and `locales.test.ts` asserts that (en "family", mr "कुटुंब", hi "परिवार").
Mutation-checked by removing the word from one Marathi question.

### Government employment is a third answer, not a yes/no
4.1(b)(iii) and (iv) except Multi Tasking Staff, Class IV and Group D. Collapsing the answer into
yes/no would disqualify exactly the poorest government-employed families, so the question offers
none / group_d_mts / other, and only "other" fails. Mutation-checked: moving `group_d_mts` into the
fail list fails a test.

### Rule logic in Python, rule data in the database
`SchemeRule` rows say which rule applies to which scheme with what parameters and from which clause;
`rules.REGISTRY` holds what each rule does. No rule language is stored in the database. A seeded rule
code with no implementation refuses the whole seed, and a test asserts every seeded code resolves.
A question no rule reads also fails a test, so the catalogue cannot drift away from the rules.

### Scheme rows are not demo data
Every other seeded record carries `is_demo_data=True` so invented data never looks real. Scheme rows
are set to False: they are published government facts with a citation, and marking them demo would
make the UI warn that they are not real. The honesty requirement is met instead by
`source_citation`, `source_read_on`, `recheck_before` and a per-rule `source_clause`, all rendered
on the detail screen.

### There is no apply endpoint, and a test keeps it that way
yojanamitra tells a farmer what they may qualify for, which documents they need and where to go. The
application happens on the government portal, in the farmer's hands. A farmer who believes this app
applied for them, and it did not, misses the scheme - the exact harm the module exists to prevent.
The detail screen says so in words, and `test_there_is_no_apply_endpoint` walks the URL tree (after
asserting the scheme routes exist, so it cannot pass vacuously).

### industrial_buyer is no longer self-service (D7; supersedes the heading below)
Migration `core/0009_industrial_buyer_not_self_service` sets `self_service=False`. `/roles/` and the
register serializer both filter on `self_service`, so the registration screen (which renders
`/roles/`) drops it with no frontend change, and a direct register call is refused with 400
(`test_cannot_self_register_privileged_roles[industrial_buyer]`). The role, its two seeded demo
accounts and its `/welcome` landing stay; no backend feature was added. Reverse the migration when
the residue buyer side is built.

### (superseded) industrial_buyer stays registrable but has no screens until its function is decided
Residue buying is the only plausible job for this role, and the residue API is farmer-only. Building
a buyer side means new endpoints, ownership rules and invariants, which is a product decision, not a
patch. Until then the role lands on `/welcome` ("tools arrive as each module goes live"), which is
true. `scheme_admin` is not self-service, so it is not a dead end for ordinary users. Nothing
is faked in the UI (no control without a backend).

### Pillow added as a runtime dependency
`ImageField` needs it and it was never listed. Pinned `Pillow==12.3.0`, a binary wheel for the
python:3.12 image, so no compiler is needed in the Dockerfile. Found while writing the smoke script.

### SMS goes through an Android phone gateway, not a paid provider (yet)
A paid provider needs a vendor account and, in India, DLT registration, which CLAUDE.md rules out
for the free pilot. `core.otp.SmsGatewayOTPBackend` talks to the open-source SMS Gateway for Android
app in local server mode (stdlib `urllib`, no new dependency, no account). Delivery failure raises
`OTPDeliveryError`: the API answers 503 `sms_unavailable`, the challenge is deleted so a failed send
neither counts toward the hourly cap nor stays valid, and the code is never logged or put in an
error message. The request body uses the gateway's current `textMessage` form; if a phone's app
version rejects it with 400, the older `"message": "<text>"` form is the one to try. Tested with the
network faked; not yet tried with a real phone.


### Registering a phone that already has an account is refused before any SMS (phone enumeration tradeoff)
`POST /auth/otp/request/` takes a `purpose`: `login` (default, unchanged) or `register`. For `register`,
an existing phone gets 409 `{"code": "phone_registered"}` before a code is created or the SMS backend
is called, and it does not count against the per-phone hourly limit. Before this, the request sent a
real SMS (a cost on a phone gateway, and a text to someone who never asked) and only the final
register step answered 409, after the person had typed the code.

The tradeoff is deliberate: this endpoint now tells an anonymous caller whether a number has an
account, which a generic 202 would not. We accept it because (1) the final register step already
answered 409 for the same fact, so nothing new is disclosed, only earlier; (2) a farmer told "you
already have an account, sign in" is the better outcome than a code that can never be used;
(3) the per-source ceiling `otp_request` (5/min) still applies and limits walking a list of
numbers; and (4) the phone is a login name, not a secret. What it does not stop: a patient
attacker spread over many sources. If that becomes a concern, the mitigation is to answer 202 for
both and send the existing owner a "someone tried to register your number" message instead, at the
cost of a confusing flow for the honest user.

## Production serves JSON only (2026-12-17)
`config/settings/prod.py` sets `DEFAULT_RENDERER_CLASSES` to `JSONRenderer`. The browsable API page is
a developer tool; on a public site it lists every route and form field for strangers. Development
and tests keep it. The test runs production settings in a fresh process and was proven by adding
the browsable renderer back (the test then fails).

## Sign-in is username + 6 digit PIN; the phone is verified once (2026-12-17)
Sending an SMS for every sign-in made the product depend on one Android phone on the home Wi-Fi, cost an SMS per login and put the phone number on the sign-in page. Now the phone is proved by OTP at registration and when a forgotten PIN is reset, and daily sign-in is a username and a 6 digit PIN.
- **A PIN has only 10^6 values**, so the lockout is mandatory, not optional: 5 wrong PINs lock the account for 15 minutes (`PIN_MAX_FAILED`, `PIN_LOCK_MINUTES`), counted under a row lock so parallel guesses cannot skip the counter, plus a per-IP throttle (`pin_login`, 10/min). The right PIN is refused during a lock. The cost is that someone who knows a username can lock that person out for 15 minutes; resetting through the phone code clears it.
- Wrong username and wrong PIN return the same 401 body, and an unknown username still pays for one password hash, so neither the response nor the timing says which was wrong. Registration still tells you a username is taken (409), which is unavoidable for a public name.
- The PIN is stored only as a Django password hash. Trivial PINs (one digit repeated, 123456-style runs, repeated pairs/triples, a 6 digit run inside the user's own phone) are refused. Staff and superusers cannot sign in with a PIN.
- Usernames have no format rules (user's decision, 2026-12-18): any text, 1 to 40 characters, any language, spaces allowed. They are stored trimmed, with runs of spaces collapsed, and lower-case, under a UNIQUE index (NULL allowed for accounts created before this change). A username is set once and cannot be changed. The only protections are that rule and uniqueness; staff accounts cannot PIN-login whatever their name, so a name like "admin" grants nothing.
- Older accounts (OTP only) keep the OTP route `POST /auth/login/` and are asked to choose a username and PIN afterwards through `POST /auth/set-credentials/`. That same route is the forgot-PIN flow: prove the phone with a code, then set a new PIN.
- Registration order checks the username and PIN before the code is consumed, so a taken name does not waste an SMS.
- Demo sign-in (`DEMO_LOGIN_ENABLED`, default off, `DEMO_LOGIN_PIN`) lets evaluators sign in to seeded `is_demo_data` accounts without SMS. It never accepts the shared PIN for a real or staff account, and `GET /auth/demo-accounts/` is a 404 while it is off. Never enable it on a deployment that holds real farmers.

## No phone number and no SMS at all; an admin resets a forgotten PIN (2026-12-18)
Supersedes the section above about verifying the phone by OTP. The SMS route depended on one Android phone on the home Wi-Fi, and in practice code-style messages from an ordinary SIM were not delivered to other people's numbers (a plain hand-typed text arrived; the code did not). The user chose to remove the phone number from sign-up and sign-in entirely.
- Registration is name, role, username, PIN. `User.phone` stays as a nullable, unused column (older rows, demo data, `createsuperuser`); nothing asks for it or sends to it. `core/otp.py`, `OTPChallenge`, the SMS gateway backend and the OTP endpoints are removed.
- **Cost, stated plainly:** there is no proof that a person is who they say, anyone may register any username, and a forgotten PIN cannot be recovered by the person. A platform admin issues a temporary PIN (`POST /auth/reset-pin/`, returned once, `Cache-Control: no-store`, never logged, deliberately not behind the idempotency table because that would store it), which sets `must_change_pin` so the person must choose their own at their next sign-in. Each reset writes an `AuditLog` row (`pin.reset`, reason `SUPPORT_REQUEST`) and an in-app notification to the person. Admins cannot reset staff accounts or themselves.
- The per-account lockout (5 wrong PINs, 15 minutes) and the per-source throttles (`register`, `pin_login`) are now the only brute-force protection. Registration is throttled per source (10/min); there is no CAPTCHA.
- FPOs used to invite a farmer by phone number. They now invite by the farmer's **username** (`farmer_username`).
- Accounts created before this change have no username and cannot sign in; they must register again. The first platform admin is created with `manage.py create_app_admin`.


## Map step: place search by OpenStreetMap Nominatim, plus GPS (2026-12-18)
Every map that lets a person pick a spot (farm, produce, equipment, delivery place) now has a search box and a "use my current location" button. Search uses the public Nominatim server: free, no account, no key, so it stays inside the no-vendor rule. Its usage policy allows about one request per second and forbids autocomplete, so the search runs only when the person submits, results are limited to India and six rows, and the query text is sent to nominatim.openstreetmap.org. Heavy use should move to a self-hosted Nominatim (same code, change `ENDPOINT` in `lib/geocode.ts`). If the search or GPS fails, a message points the person back to tapping the map, which always works.

## Phase 8: farmer profile feeds scheme matching (2026-12-19)
- **Audit result: no new stable profile fact was needed.** Every seeded rule reads only: farm count, `FarmerProfile.operational_area` (both already on the profile) and 11 dated declarations already in `questions.py`. The rules `state_allocation_dependent`, `needs_state_notification` and `premium_cap_only` read no farmer fact at all (PM-KUSUM and PMFBY stay UNKNOWN until the State notifications are read; no question can change that). We did not ask for crops, caste, gender or machinery wishes: no sourced rule reads them (SMAM's 50% vs 40% rate is a benefit amount, not eligibility).
- Declarations stay dated self-declarations (a pension or job can start next year); the profile screen groups them in three steps by `Question.step`: land (institutional holder, land record seeded, tenant documents), family (the 7 PM-KISAN family exclusions), papers (Aadhaar-seeded bank, e-KYC). The "crops and needs" step was dropped because nothing reads it.
- **"I don't know"** is the answer code `unknown`. The API accepts it and deletes any stored answer, so the rule returns to UNKNOWN. It is never stored as a row.
- "Why asked" (`used_by`) is derived from the seeded rules at request time, so it cannot drift from what the rules actually read.
- Auto-match needed no new endpoint: eligibility is computed live on `GET /schemes/eligibility/`, and a profile edit already refreshes the snapshot through the `farmer.profile_updated` outbox event. The panel (profile and Home) refetches after saving.
- mahadbt_mechanization has status `unknown` in the registry and is hidden everywhere (existing rule), so 5 schemes show.

## Schemes live on one page; the Home and Profile panels are removed (2026-12-19)
Supersedes the part of the 2026-12-18 profile work that put "Schemes for you" on Home and the question steps on the Profile. Feedback from the farmer-side test: it was confusing and the schemes belong on the Schemes page. Now: Home and Profile carry no scheme panel. The Schemes page (`/schemes`) has a search box over every scheme in the registry (name, one-line summary and issuer, in the language on screen, no server call), one flat list sorted likely, action needed, needs answers, ruled out, and one "Answer questions" card (distinct unanswered questions counted once) that opens the existing questions sheet. The grouped headings, the collapsed ruled-out section, `SchemesForYou` and `ProfileSchemeQuestions` are deleted. The operational-area field stays on the Profile because it is a profile fact, not a scheme question.
"Search all schemes" is limited by the registry, not by the page: only schemes in `docs/SCHEME_SOURCES.md` may be listed, and today that is five shown plus MahaDBT, which is hidden because its status is unknown. Adding more means reading each scheme's official source first.

## Schemes ask questions only; no document lists or document questions (2026-12-20)
Farmers upload their papers on the government portal themselves, so the scheme flow no longer talks about documents. Removed: the "What you need" card on the scheme page, and the two document-style questions, "land papers for the field you want to insure" (PMFBY 3.1) and "land record entered on the scheme portal" (PM-KISAN, PIB 2330414). The conditions are still true and still sourced, so they are not dropped silently: each now appears on the scheme page under "What we could not check" (`land_record_checked_by_portal`, `land_papers_checked_by_portal`) and no longer changes the "may suit you" result. The scheme documents data stays in the registry and API, unused by the screens. Kept, because they decide whether money reaches the farmer and are portal or bank status rather than papers: "Aadhaar-linked bank account" and "e-KYC done". The 9 questions that remain are all select-one (yes/no, or none/other for government employment); numbers (operational area, farm area) are typed where they are entered. No rule reads free text, so no typed answers were added. Run `manage.py seed_schemes` on every deployment so the registry drops the two rules.

## D-12: a listing needs a photo before it opens (phase 8)
- `services.publish_listing` raises `MarketRuleError(code="listing_needs_photo")` (HTTP 400) when the listing has no photo. Drafts can still be saved without one; the rule is on the draft-to-open step, which is the only path to `open`.
- Seeded demo listings get a generated green "DEMO PHOTO" card (Pillow, no network) instead of exempting the seed path. Chosen so that every open listing in the database satisfies the rule, demo or not, and the card cannot be mistaken for a real photo. `seed_market` attaches it only when a listing has none (idempotent).
- Not a database constraint: a photo lives in another table and listings can be seeded directly in tests; the three PostgreSQL invariants in CLAUDE.md are unchanged.
- Frontend: the draft card says why Publish is off (`aria-describedby`), the photo button is tagged "Required", and the new-listing form tells the farmer a photo is needed after saving. Camera capture and client-side compression are untouched.

## D-13: grade descriptions are the app's own guide (phase 8)
Asked for official, sourced descriptions; found none for A/B/C (Agmark names classes per crop). The owner chose to keep A/B/C with general descriptions. Shown as a three-line guide plus "not a government grade" under both grade dropdowns (listing form, requirement form), and as short option labels ("A: Best"). Details and sources in docs/GRADE_SOURCES.md. Grade stays required; it was not made optional.

## Listing place names (phase 8, owner request during walkthrough 2)
Buyers see a place name ("Village, Taluka, District") on every listing card instead of coordinates. Stored as `Listing.location_name` (migration 0004), set by the farmer's browser when the pin is chosen (OpenStreetMap Nominatim reverse lookup, free, no key, same service the place search already uses) and sent with the listing. Existing and seeded listings are filled by `manage.py name_listing_locations` (one request a second, per Nominatim policy); `seed_market` does the same best effort. If a lookup fails the listing is saved without a name and the card says "Place not named"; coordinates are never shown to buyers. Names are stored in English so every buyer reads the same text. Privacy note: a buyer now reads the place of the farmer's produce to village level, which is what was asked; the exact point is still in the API (`location`) and used for the map and distance, unchanged.

## Contact phone and order advance (phase 8, owner request)
**Why:** the old "Record a payment" ledger only recorded payments after the fact and left the buyer not knowing whom to pay or how much. Buyers and farmers settle directly; the app now tells the buyer the farmer's contact number and the advance to pay.
- **Contact phone is not a login.** `FarmerProfile.contact_phone` (optional, stored as the 10 digit Indian mobile, `+91` accepted on input, CHECK constraint `^[6-9][0-9]{9}$` in PostgreSQL). Sign-in stays username + PIN, no SMS is ever sent, `User.phone` is untouched. The CLAUDE.md rule is reworded to say exactly this.
- **Who sees it.** The profile endpoint returns it only to its owner. A buyer gets `seller_contact_phone` on an order only once the status is confirmed or later; never on a listing, a pending order or a cancelled-while-pending order. A pooled FPO lot has no single farmer, so it returns null.
- **Hint, no financial detail.** The field and the confirm sheet (when no number is saved) say: give a phone number linked to your bank account or UPI. The app never asks for a bank account number, UPI ID or any other financial detail.
- **Advance.** The farmer enters a whole percentage 0-50 (default 0) on the existing named `confirm` action. The server computes `total * percent / 100` in DECIMAL, rounded once, half up, to the paisa, and stores percent and amount (`order_advance_percent_0_50`, nonneg and "received needs an amount" CHECKs). The client never sends an amount, and status stays unwritable.
- **Advance received.** `POST /market/orders/{id}/advance-received/`: farmer-only, after confirmation, refused (400 `advance_none`) when the advance is 0 and (409 `advance_already_received`) when already marked; idempotency-key replay returns the first answer.
- **Old payment sheet left in place.** It now overlaps: both let a buyer settle an order. "Record a payment" can still record any amount up to the total (including the advance); the advance card is only a prompt and a farmer's acknowledgement, and does not feed the ledger. Decide later whether to remove the ledger or link the two.
- **Demo data.** Demo farmers get no phone: a made-up number could belong to a real person. For walkthroughs use a clearly fake test number.

## Advance linked to the payment ledger (phase 8)
- The advance is one ordinary `core.Payment` row flagged `is_advance=True`, method `direct` ("paid directly"), so the existing DB trigger keeps `Payable.amount_paid` right and "remaining" is always total minus everything recorded. A partial unique index (`payment_one_advance`) allows one advance row per order: a retry or a second press cannot add another, enforced in PostgreSQL, not only in code.
- The row is created already acknowledged, with the farmer as the declarer, inside the same transaction as `advance_received_at`. The farmer pressing "Advance received" is the acknowledgement, so no second step is needed.
- If other payments already leave no room for the advance, marking is refused (409 `advance_exceeds_total`) and rolled back, rather than letting the ledger and the advance card disagree.
- Clients cannot declare method `direct` (`Payment.DECLARABLE_METHODS`); only the advance action writes it.
- Existing orders are fixed by the management command `backfill_advance_payments`, not a data migration: it must skip orders with no room and report them, which a migration cannot do cleanly. Safe to repeat.
- An advance not yet marked received does not reduce "remaining"; the sheet says "Advance Rs X not yet confirmed by the farmer".

## Language picked on the sign-in screen (D-27)
A language tapped before signing in is kept for the session. It is saved to the account only if it differs from the saved one (one PATCH). No tap means the account language applies, as before. Sign out clears the pick.

## Order actions in the thumb zone (D-28)
Confirm, dispatch, advance received, record a payment sit in one fixed bar above the tabs (static on desktop). Cancel and reject are in their own card at the end of the page, far from the confirming actions. The per-payment "Mark as received" buttons stay on their ledger rows because they act on one row, not on the order.

## In-app notifications (phase 8)
- **In-app only.** No SMS, email, push or third-party service. The earlier optional ntfy push (`NTFY_BASE_URL`) was removed with `core.services.notify`, since the owner ruled out push and a vendor-shaped integration.
- **Kind code and parameters, never text.** `Notification` stores `kind`, `params`, `link_type`, `link_id`. The reader's app writes the sentence from i18n keys `notifications.kinds.<kind>`, so one row reads correctly in mr, hi and en. The old `title`/`body` columns were dropped (migration 0016 also deletes old rows other than the schemes notice, which held English text and old kind codes).
- **Through the outbox.** A module calls `core.notifications.notify_users(...)` inside the action's transaction; that writes one `CoordinationEvent` (`notification.create`). The core handler turns it into rows. No module touches the Notification table, and `core` imports no module. Delivery is idempotent twice over: the outbox's unique (event, handler) row, and a unique (source_event, recipient) constraint on the table. A rolled-back action leaves no event.
- **Latency.** Rows appear when the drain task runs (celery beat, every 10 s), then the app's 30 s poll shows them: up to about 40 s. That is the price of using the outbox.
- **Params are an allow-list** (`ALLOWED_PARAMS`): actor name, crop and unit codes, quantity, amount, resource name, FPO name, counts, scheme codes, document type code. A key containing phone, pin, password, token, reason or upi is refused, as is anything not listed. A document read tells the farmer that an administrator opened a document, with no reason code.
- **Who is told:** the other side only. The actor is never told about their own action; a cancel tells whoever did not cancel; acknowledging a payment twice tells once. A PIN reset tells nobody (the person cannot sign in to read it). Beyond the list in the request I also notify: counter-offer, offer withdrawn, payment acknowledged, booking cancelled, booking payment recorded, FPO consent granted and revoked, and "newly eligible schemes" (which already existed).
- **Polling.** `GET /notifications/unread-count/` returns one number; the list loads only when the page opens. react-query's interval pauses while the tab is hidden and refetches when it is visible again. `read` and `read-all` are idempotent, so retry-safe without a key.
- **Retention.** Read notifications older than 90 days are deleted by celery beat task `core.tasks.delete_old_read_notifications`, once a day (already in `CELERY_BEAT_SCHEDULE`, so the existing `beat` container runs it). By hand: `manage.py prune_notifications [--days N]`. Unread ones are never deleted.
- **Header at 360px.** Adding the bell overflowed the top bar. Buttons are 44px, the logo is hidden below 420px.

## Smoke-test listings (phase 8)
`scripts/smoke_prod.py` now closes its listing through the app's close action and runs `manage.py close_smoke_listings` (close plus `is_demo_data=True`) in a `finally`, whether or not a step failed. It finds them by the description "smoke test listing" or a farmer named "Smoke ...". The command is idempotent. A client cannot mark data as demo, so that half is a management command; if docker is not available the script prints the exact command and exits 2.

## Demo platform admin and "Just for evaluation" (phase 8, owner request)
- The sign-in dropdown never lists staff accounts, and the real `admin` has a real PIN, so it is not added. Instead `seed_demo` creates `demo_admin_1` (role platform_admin, `is_demo_data=True`, not staff), which uses the shared demo PIN like every demo account and appears in the dropdown while `DEMO_LOGIN_ENABLED` is on.
- Because that PIN is shared, a demo admin is confined to demo people: a PIN reset of a real account answers 404 and opening a real farmer's document answers 403 (nothing audited, nothing notified). Residual: a demo admin can still list data that any admin role sees; it cannot change or open real people's PINs or documents.
- The label now reads "Try a demo account (Just for evaluation)", translated for mr and hi.

## Demo admin audit, stale chunks, service worker (phase 8)
- **Demo admin confinement is one helper.** `core.access.confine(user, qs, *paths)` excludes any record with a person flagged `is_demo_data=False` on it, but only for a demo platform admin. Every admin list (farmers, farms, FPOs, memberships, documents, listings, requirements, offers, orders, payments, sale lots, equipment) goes through it, so a record that mixes a demo and a real person is hidden too. Real records are therefore 404; the document read keeps its explicit 403 and the PIN reset its 404. Permissions themselves are decided by role, so the demo admin and the real admin have the same feature set.
- **Stale chunks.** A stale chunk after a redeploy reloads the page once per chunk name (flag in sessionStorage, cleared 15 s after a healthy start). The second failure, or any other crash, shows a translated friendly screen with one 44px Reload button inside the app shell. Every route has this `errorElement`, so the library's raw "Unexpected Application Error" can no longer appear. Storage blocked means no reload (no loop is ever possible).
- **Service worker.** It still caches fonts only. On activate it now deletes every other cache; page navigations are fetched with `cache: 'no-store'` and never answered from a cache; the worker is registered with `updateViaCache: 'none'` and asked to update on each visit. App chunks and index.html were already uncached (nginx `no-cache` on index.html and sw.js).
- **nginx and /admin/.** Django's admin owns `/admin/`, so the app route `/admin/pin-reset` returned a redirect to Django on a reload or deep link. It now has an exact-match location that serves the app; a test requires one for every app route under `/admin/`.

## Information-only scheme catalogue (2026-12-20)
- **Why no automation.** Two feasibility passes (docs/SCHEME_INGESTION.md) found no official source that is machine-readable without a key or account, allowed by robots.txt, and readable in its terms. So the catalogue is filled by hand from official pages I could read, each recorded with its exact URL and read date in docs/SCHEME_SOURCES.md. The `seed_catalogue` command is the only writer.
- **Separate from the rule-checked schemes.** `CatalogueScheme` has no rules, questions or verdicts and is never evaluated; `Scheme` and its rules are untouched. The API field list has no verdict field and a test fails if one appears. A catalogue scheme that is also a rule-checked one is simply not in the catalogue (none overlap today), so there is no merge logic and no mapping table to get wrong.
- **Own wording, English only.** The benefit is one short line in my words with the source's figures. Marathi and Hindi screens show the English line with a label "translation pending review"; nothing is machine-translated.
- **Suggestions match facts already recorded.** Only two tags can be answered from the profile: `has_farm` (the farmer has a farm) and `small_farm` (farm areas add up to 2 hectares or less; the 2 ha figure is the one stated in the PM-KMY release; an unknown farm area means no match, never zero). Every other tag is search-only. Crop type is not used: crops live in other modules' tables and this module may not read them (module boundary rule).
- **Never says eligible.** Every card says "May be relevant. Not checked by this app. Check the official portal.", shows the source and read date, and has an "Open the official portal" button. The button opens the page that was read (for most entries a PIB release or the MahaDBT scheme page, not a separate scheme website), so the farmer sees exactly what the entry was built from. No personal data goes in any link: the links are fixed strings from the seed.
- **Dates kept out.** AIF's two sources disagree on the end year, so no year is shown. KCC's possible Rs 5 lakh limit (Budget 2025-26) was not confirmed as in force, so it is not shown.
- **Deploy.** Run `seed_catalogue` after `migrate`; re-running is safe and removes entries no longer in the list.
