# Test status

Every test, where it ran, and the result. Nothing is listed as passing unless it was run.

## The three environments

| Label | What it is | What it proves |
|---|---|---|
| **real** | Docker: `postgis/postgis:16-3.4`, Python 3.12, `make test` | everything. **Not run yet** (no Docker on the dev machine). |
| **shim** | Windows, Python 3.13, **real PostgreSQL 16.10**, but geography columns stored as hex-EWKB text and `postgis`/`btree_gist` skipped (this machine's Application Control blocks every extension DLL, including `btree_gist.dll`). | real PG constraints, row locks, transactions, ORM, views, permissions, consent, outbox. **Not** spatial SQL (`ST_DWithin`, `ST_Distance`, GIST), **not** the extension-creation migration ops, **not** the EXCLUDE constraint. |
| **local** | same machine, no database | pure logic |

The shim lives outside the repo (scratchpad) and is not part of the project.

## Phase 4 run (shim): 164 passed, 1 expected failure (extensions), 3 skipped; `ruff check .` clean
`tests/test_fasalmitra.py` (4 tests, all pass). The gate test attaches a confirmed harvester, a confirmed labour crew, a pending tractor and a cancelled sprayer to a plan, changes the harvest date, and asserts: the three live bookings are flagged (`needs_reconfirmation`, reason `harvest_date_changed`), the cancelled one is not, and **every booking's status, start and end are unchanged**; `harvest.date_changed` and three `booking.needs_reconfirmation` events are on the outbox; the provider sees `reconfirm` in `transitions`, `complete` is refused 409 `booking_needs_reconfirmation` until the provider reconfirms; the farmer's plan view shows live state. Other tests: an unchanged date flags nothing and PATCH cannot move the date; another farmer gets 404, a buyer 403, and a farmer cannot attach someone else's booking or attach one twice; `order.confirmed` is drained from the outbox, creates the plan and commitment (replay changes nothing) and the machinery suggestions come from `khetisadhan.services`. **Mutation check:** replacing the `flag_for_reconfirmation` call with `[]` failed the gate test (restored). `test_boundaries.py` still passes: fasalmitra imports only `khetisadhan.services` and `kisanmandi.services`.
Not provable on the shim: distance-ordered machinery suggestions (PostGIS); the plan suggestions fall back to name order there.

## Phase 3 run (shim): 158 passed, 1 expected failure, 3 skipped; `ruff check .` clean

`pytest -rs` skips, all for the same stated reason (need real PostGIS / btree_gist, i.e. Docker): `test_database_refuses_two_confirmed_bookings_over_one_interval` (**the DB-level half of the Phase 3 gate**), `test_geographic_search_orders_by_distance_and_applies_the_radius`, `test_matches_are_ranked_and_explained_with_translatable_keys`. The one failure is still the extensions test. `tests/test_khetisadhan.py`: 16 tests, 14 pass, 2 skip. Passing on the shim: API 409 naming the conflicting window (`code: booking_conflict`, params resource/starts_at/ends_at), 3 concurrent approvals over overlapping windows confirm exactly one, storage capacity (peak overlap, 409 with `free`), 4 concurrent storage approvals never exceed capacity, availability windows, ownership/role rules, status not writable, non-geo search with free-window filter, idempotent create (retry replays; 3 concurrent retries create one; errors not stored).

**What the gate does and does not prove here.** The service takes a row lock on the resource, so the API/concurrency half is proven on real PG 16. The `EXCLUDE USING gist` constraint `booking_no_overlap_when_confirmed` is in the migration but the shim cannot create it (no `btree_gist`), so *the database refusing a raw overlapping insert is unproven on this machine*. The scratch shim skips ExclusionConstraint SQL; the test detects the missing constraint and skips rather than passing. Prove it with `docs/VERIFY_ON_DOCKER.md` step 3.

Stalled-run note: no hang occurred in the Phase 3 runs (112 s full suite). If one recurs, capture `pytest --timeout` / `py-spy dump` before killing (see VERIFY_ON_DOCKER.md).

## Backend, shim run, before Phase 3 (138 passed, 1 failed, 1 skipped)

| File | Passed | Failed | Notes |
|---|---|---|---|
| `tests/test_auth.py` | 19 | 0 | registration, OTP single-use/attempt lock/hourly limit, login, refresh, role claim |
| `tests/test_permissions.py` | 12 | 0 | role on route, FPO-only registration, consent actions farmer-only, status writes rejected, schema served |
| `tests/test_ownership.py` | 16 | 0 | other farmer's farm is 404 on GET/PATCH/PUT/DELETE; geometry and unit validation; DB CHECKs |
| `tests/test_fpo_consent.py` | 14 | 0 | no access before consent; read vs manage; revocation immediate; history kept; re-grant |
| `tests/test_documents.py` | 8 | 0 | signed URLs, expiry, tamper, admin reason + AuditLog row, FPO never sees documents |
| `tests/test_outbox.py` | 9 | 0 | idempotent drain, retry, max attempts, handler IntegrityError is a failure |
| `tests/test_seed.py` | 1 | 0 | 100 farmers, 1 FPO, 3+2 buyers, all `is_demo_data`, idempotent, Nashik bounds |
| `tests/test_roles_seed.py` | 2 | **1** | the failure is `test_postgis_and_btree_gist_created_by_migration`: expected under the shim, which skips extensions. Must pass under **real**. |
| `tests/test_kisanmandi.py` | 17 | 0 | 1 skipped (needs PostGIS). Concurrent oversell (6 confirms of 4 units on a 10-unit listing: exactly 2 win, the rest 409), raw concurrent increments stopped by the CHECK alone, one open lot per listing under 4 concurrent contributions + direct unique-index violation, offer alternation (service and DB CHECK), named-action API, role/ownership rules |
| `tests/test_boundaries.py` | 17 | 0 | import graph + string refs + self-tests that the checker detects violations |
| `tests/test_geojson.py` | 23 | 0 | GeoJSON validation and phone normalisation |

Mutation check (shim): removing `consent_granted` from FPO access failed 4 tests; removing the owner filter failed 1; letting read-scope FPOs write failed 1. All restored.

## Other checks that ran

- `ruff check .`: clean. `ruff format`: applied.
- `manage.py check`: no issues. `makemigrations --check --dry-run`: no drift.
- `manage.py migrate` on real PostgreSQL 16.10 (shim): all migrations of `core`, `coordination`, `kisanmandi` applied, including CHECK constraints, partial unique indexes and the `round % 2` constraint.
- `manage.py spectacular --validate`: 0 errors.
- Frontend (scratch toolchain, same library versions as `package.json`): `tsc --noEmit` clean, `vitest` 10/10, `vite build` OK. Pinned Vite 8 / Vitest 5 cannot run on this machine (native binding blocked).
- **Browser run** (shimmed backend + built frontend, Chrome): registered a farmer through the UI, signed in, created a farm by clicking the map, hard-reloaded and saw it again (20.05412, 73.84403, 2.500 acre); switched to Marathi; signed in as the demo FPO admin and confirmed the FPO sees exactly the 60 consenting farmers' farms (80 farms) and none from the revoked or pending ones. Found and fixed one bug this way (register role select out of sync with form state).

## Not run

- Everything under **real** (PostGIS, extension migration, the spatial matching SQL, `make up`, `make test`).
- `test_kisanmandi.py::test_matches_are_ranked_and_explained_with_translatable_keys` (skipped: needs PostGIS spatial SQL).
- khetisadhan invariant 2 (EXCLUDE) is Phase 3.

## Bugs the Phase 2 tests found (fixed)

- `OrderViewSet.dispatch` action shadowed Django's `View.dispatch`: every request to the order endpoints returned 500. Renamed the method, kept URL `/dispatch/`.
- `select_for_update()` with `select_related` across a nullable FK is rejected by PostgreSQL; all such locks now use `of=("self",)`.

## Phase 2 browser run (shimmed backend, built frontend, Chrome)

Farmer created an onion listing by clicking the map, published it; a demo agri buyer saw it (drafts are 404 to buyers), placed a 4-quintal order; the farmer saw Confirm/Cancel (the buyer saw Cancel only), confirmed it; the timeline advanced, the history rendered in Marathi, and the API showed committed 4.000 / available 6.000. Bugs found this way and fixed: unit select out of sync with form default, missing label for the `create` order event.

## Phase 2 UI not built yet

Offers (counter/accept), procurement requirements and match results, FPO sale lots and payment declaration have working backends (tested above, except matching SQL) but **no screens yet**. No control exists for them, per the "no UI without a backend" rule's mirror image: nothing is shown that does not work.

## Frontend redesign (scratch toolchain)

`tsc` clean, `vitest` 33/33 (adds token contrast tests and role navigation), `vite build` OK. Browser (Chrome, 360px iframe, mr/en): Home, Market and order timeline viewed as farmer. **Not verified:** hi at 360px, desktop width after redesign, auth screens, the farm/listing create sheets, offers, lots, payment, requirements and match screens (match needs PostGIS), keyboard/focus pass.

## Frontend toolchain
- `frontend/` on Vite 6.4.6 + WASM overrides (see DECISIONS.md): `npm install` OK, `tsc --noEmit` exit 0, `vitest run` 4 files / 33 tests passed, `vite build` OK, all natively from `frontend/` on this machine.
- TODO (once Docker / an unrestricted machine exists): one build with the `overrides` temporarily stripped; record pass/fail here. Not yet run.
- Backend (Postgres shim, no PostGIS), re-run after the payment, seed_market and serializer changes: **144 passed, 1 expected failure** (frontend vitest: 36 passed) (`test_postgis_and_btree_gist_created_by_migration`, the shim skips extensions), **1 skipped** (PostGIS spatial matching). Run with `DJANGO_SETTINGS_MODULE=nogis_settings`; the e2e (console OTP) settings fail the OTP tests by design.

## Screens viewed (browser, 360px wide via same-origin iframe)
| Screen / path | mr | hi | en | desktop |
|---|---|---|---|---|
| Register (2 steps) | viewed; language kept after sign-up (re-tested on final build, server stores mr) | - | viewed | - |
| Home (farmer), hero furrow | viewed (furrow faint, clear of text) | viewed | - | - |
| Farms: empty, map pick, create sheet, saved | viewed | - | viewed | - |
| Listing create sheet + publish, list | viewed | - | viewed | - |
| Order sheet (buyer) + place | viewed | - | viewed | - |
| Order detail + farmer confirm | viewed | viewed | viewed | viewed |
| Home / Farms / Listings (farmer) | - | - | - | viewed (mr) |
| Offers: buyer send sheet, farmer view + counter sheet, turn alternation | counter + farmer view viewed | - | buyer send viewed | - |
| Requirements: empty, create sheet (map step + details), saved card | viewed | - | - | - |
| Requirements: "view matches" | UNRUN (needs PostGIS) | | | |
| Payment: declare sheet (buyer), seller confirm | viewed | - | - | - |
| Sale lots: FPO empty, create sheet, created lot, add-listing sheet (empty state) | viewed | - | - | - |
| Sale lots with items: FPO view (5 farmers, 36 quintal), add-listing picker, buyer view, buy whole lot, order with per-farmer lines (sums checked: 64800.00) | viewed | - | - | - |
| Match results | UNRUN (needs PostGIS) | | | |
| **Phase 4** Crop plans list (Marathi plan cards, new-plan sheet), plan detail (date, attached booking, free machinery from khetisadhan), change-harvest-date sheet with the warning, flagged booking card (red border + pill, times unchanged); provider "for my resources" card showing Reconfirm, which clears the flag | viewed | - | - | - |
| **Phase 3** Equipment find (chips, list/map toggle, near me, cards) | viewed | - | - | - |
| Phase 3 request-booking sheet (step 1 dates, step 2 review, send) -> bookings card | viewed | - | - | - |
| Phase 3 bookings: provider "for my resources" card (approve / decline), 409 conflict message naming the window | viewed (message in Marathi with localised dates) | - | viewed (empty state, tabs) | viewed (empty state; English provider profile pref also seen) |
| Phase 3 my resources, add-resource sheet (step 1, step 3 map), availability sheet; hardware Back closes the sheet | viewed | - | - | - |
Phase 3 360px findings, fixed: review step printed a US-format date (now `dateTime` in the UI language); the 409 message printed raw UTC ISO timestamps (ErrorList now formats `starts_at`/`ends_at`); a duplicate English toast appeared beside the translated error (removed); a provider saw both Decline and Cancel on a pending request (Cancel hidden when Decline is offered); Leaflet zoom buttons were 30px (now 44px, CSS). No horizontal overflow (scrollWidth == clientWidth) on Find; no control under 44px on Find except the off-screen skip link. Measured with a same-origin 360px iframe against the production build on :5174 and Django on :8001 (the original :5173/:8000 pair was left running).
**Not verified on Phase 3:** swipe-to-dismiss (no touch device; only the Back button was exercised), native datetime-local pickers (opened state is drawn by the browser), Leaflet *marker* hit area (default 25x41 px icon, under 44px wide: needs a custom icon), tab order, the storage-booking form (units/capacity hint) and Hindi/English walk of the new screens beyond empty states.
| Keyboard / focus pass (real key presses, desktop width, mr) | done for: sheet focus trap, Escape + focus return, skip link, focus ring on nav/buttons. NOT done: tab order on every screen, native date/select pickers | | | |

Found + fixed in walk-through (a): registering in Marathi reverted the UI to English after sign-up (server stored 'en'); now the chosen language is saved to the profile on register. No horizontal overflow at 360px (scrollWidth == clientWidth) on Listings.

Also fixed: `<html lang>` stayed `en` in mr/hi; now follows the UI language (src/lib/i18n.ts).

Found + fixed on the Offers screen: (1) the counter Sheet rendered inside its animated Card (fixed positioning trapped by the ancestor); Sheet now portals to <body>. (2) Sheet focus went to the Close button; now the first field. (3) `unitName` tolerates a missing unit. A stale Django process (started before the serializer change) was what made the unit show as `units.undefined`; after restart the API returns it.

Touch-target sweep (360px, farmer order page): only the toast close button was under 44px (26px); now 44px. Not yet swept on every screen (see keyboard/focus pass).
Observation, not changed: after declaring the full amount the buyer's "Record payment" button stays available; the server decides whether a second declaration is allowed.

Keyboard pass findings, fixed: (1) Tab escaped an open Sheet into the page behind (aria-modal but no trap) -> Sheet now traps Tab/Shift+Tab; verified 8 Tab presses stay inside, Escape closes and returns focus to the opener. (2) No skip link -> added `nav.skip` (mr/hi/en) + `#main`; verified Enter moves focus to main. Focus ring (3px sky outline) verified visible on nav and buttons.
Vitest: 33 passed after these changes; `vite build` OK.

## Payment rule (server-enforced; UI follows)
Partial payments are allowed. `services.declare_payment` takes a row lock on the order and refuses (409, message includes declared and remaining) any declaration that would take the declared sum above the order total; exactly the total is accepted. Orders expose `amount_declared` and `amount_remaining` (Decimal strings); the UI hides "Record payment" at remaining 0 and shows the remaining balance below that. Tests: `test_instalments_are_accepted_until_the_total_then_refused_with_409`, `test_concurrent_declarations_cannot_overshoot_the_total` (4 parallel 70.00 declarations against a 100.00 order: exactly one lands). Both pass on the shim. UI re-check of the hidden button in the browser: not yet done.

## Seeded FPO aggregation demo
`manage.py seed_market` (kisanmandi; run after `seed_demo`) creates 5 open onion listings from FPO members who granted *manage* consent, one open lot "Nashik onion lot" with 4 contributions (33 quintal), and a requirement. Idempotent; test: `tests/test_seed_market.py`. Found while viewing it: the add-to-lot picker offered listings already in an open lot (a DB-enforced no-go); the picker now excludes them.

## Manual test: match results (needs PostGIS; not verifiable on this machine)
Why unrun: matching uses `ST_DWithin` / `ST_Distance` on `geography` columns; the Windows shim stores geography as text and has no PostGIS. Automated twin: `tests/test_kisanmandi.py::test_matches_are_ranked_and_explained_with_translatable_keys` (skipped here, runs under Docker). Manual run, about two minutes, on any working PostGIS database (`make up && make seed && docker compose exec backend python manage.py seed_market`):
1. Sign in as the demo buyer, phone `9200000001` (OTP is printed in the backend log).
2. Market > My needs. The seeded requirement (onion, 40 quintal, up to 1850/quintal, Nashik, 100 km) is listed. Tap **View matches**.
3. Expected: the 5 seeded FPO onion listings (plus any other open onion listing in range) appear ranked best-first. Each card shows a 0-100 score, the component breakdown (weights sum to 1) and explanation sentences that are translated in mr / hi / en when the language switch is used (they come as `{key, params, text}`; switching language must change the sentences without refetching). Distance is in km and plausible for Nashik talukas.
4. Create a listing far away (pin it near Delhi, 77.2 E, 28.6 N): it must **not** appear for this requirement (outside the radius).
5. As a farmer, open one of your open listings' matches (`GET /api/v1/market/listings/{id}/matches/`): it lists the buyer requirements that listing would satisfy; a non-farmer gets 403.
6. Pass = steps 3 to 5 hold and the automated twin passes under `make test`. Record the date and result here.

## Frontend payload budget (standing rule: 300 KB per screen's initial load), recorded after Phase 3
Gzip sizes from `vite build`: entry `index-*.js` 167.6 KB, CSS 11.7 KB, Equipment page chunk 2.7 KB, Bookings 1.6 KB, My resources 2.4 KB, Sheet 1.3 KB; Leaflet map chunk 50.8 KB (lazy, only when a map shows). **JS+CSS for an equipment screen is about 185 KB: within budget.** The entry chunk carries all three locales and all shared code.
**Fonts (revised budget: fonts <= 200 KB on first load only; JS+CSS <= 300 KB per screen).** Before: Mukta Devanagari 400/600/700 (99/103/105 KB) plus Latin 400/600/700 = about 370 KB. After (decision of the user): two weights only (400, 600; the 600 face also answers 700/800), Latin cut to basic Latin + punctuation + rupee (13.6 + 13.8 KB), Devanagari left whole but with TrueType hinting removed (62.0 + 66.5 KB; verified identical cmap, glyph count and GSUB/GPOS lookup counts to the original, so conjunct shaping is untouched), `font-display: swap`, only the 400 weight preloaded (Latin always; Devanagari only for a returning mr/hi user), `public/sw.js` caches `/fonts/` cache-first. **Measured: Marathi/Hindi first load 156 KB of fonts, English 27 KB: under 200 KB, so the system-font fallback is not needed.** Not verified: how the unhinted font renders on cheap Android ROMs (viewed only in desktop Chrome at 360px); the service worker was built and served but its cache hit was not observed.

## Deferred (carry forward)
- **Idempotency keys cover Phase 3 endpoints only** (booking + resource + availability create). Backfill the Phase 2 mutation endpoints (orders, offers, payments, lots, requirements, listings) the next time each is touched.
- ~20 untranslated server error codes (translate as each endpoint is touched); tab order and native pickers on remaining screens; Leaflet marker hit area.

## Not verified (stated, not silent)
- Native browser pickers (`<input type="date">`, `<select>`) are unverified: their open state is drawn by the browser, is not reachable by the automation used here, and was never keyboard-operated in the pass. Their closed state and labels were viewed.
- Tab order was not walked screen by screen.

## Phase gates (as of this commit; "shim" = real PG 16, no PostGIS/btree_gist; "real" = Docker, never run)
| Phase | Gate | State |
|---|---|---|
| 1 Foundation | register, login, farm with map point, persists; other farmer blocked; FPO consent/revocation; test_boundaries | passes on shim (browser run + tests); real: unrun |
| 2 kisanmandi | no overselling under concurrent confirmation | passes on shim; matching + real run: unrun |
| 3 khetisadhan | DB refuses overlapping confirmed bookings, API 409 | **PASSED** (database part proven in CI after the user accepted it as open): API 409 naming the window, concurrent approvals and capacity pass on the shim; 360px Marathi pass done; the constraint is in the migration but the raw-insert refusal is PROVEN in CI (see "Proven in CI", run 48781325002) |
| 4 fasalmitra | harvest date change flags bookings for re-confirmation | passes on shim (backend gate test + mutation check) and viewed at 360px in Marathi end to end (plan, change date, provider reconfirm); real: unrun |
| 5 avsheshsetu | residue batch traces to harvest operation and farms | not started |
| 6 yojanamitra | every recommendation shows verdicts, source URL, verification date | not started |
| 7 Integration | Nashik onion workflow across all five modules | not started |
| 8 Hardening | clean clone runs documented steps and serves the demo | not started; never run on a clean clone |

## Language / width pass, risk-first (360px unless noted)
| Screen | mr | hi | en |
|---|---|---|---|
| Offers (buyer: two rounds, turn banner, accept -> order at agreed price, 2 x 1,700 = 3,400) | viewed earlier | viewed | viewed |
| Payment: partial instalment (20,000 of 64,800), remaining balance line, button stays | - | viewed | - |
| Payment: overpay -> 409 shown in the UI language with formatted amounts | verified (text) | verified (text) | verified (text) |
| Payment: fully paid -> "Record payment" hidden | viewed | viewed | - |
| Order dates (day first, Latin digits) | - | viewed | viewed |
Number/currency findings fixed: money printed ungrouped (`â‚¹64800.00`) -> Indian grouping, `.00` dropped (`lib/format.ts`, string-based, unit-tested); quantities printed as `10.000` -> trimmed; dates were US `12/9/2026, 8:32 PM` in every language -> `Intl` with the UI language, `-u-nu-latn`; server business-rule errors were English-only -> `{code, params}` from the API, translated via `apiErrors.*` (30 codes converted; uncoded errors still show the server's English text, so it is a fallback, not a gap-free guarantee).
| Requirements (list, summary line with money + date) | viewed | viewed | viewed |
| Sale lots, buyer view with items (4 farmers) / empty state | - | empty state viewed | with items viewed; empty state viewed |
Also fixed: requirement needed-by printed raw ISO -> `dateOnly`; buyers saw empty open lots -> server hides lots with no contributions (test); `seed_market` crashed on re-run after an order committed stock -> shares capped at unsold quantity (regression test fails without the fix).
Desktop in a second language: Lots (buyer, with items) and Order detail (partial payment, remaining balance) viewed in **Hindi** at 1536px; no horizontal overflow (scroll width differs from viewport only by the 15px scrollbar).
Tab order: walked with real Tab presses on **one** screen (order detail, desktop, Hindi): skip link, sidebar nav, sign-out, language switch, then page actions, in visual order, no traps. The two extra stops seen belong to a browser extension (`MERLIN-FLOATING-CTA`), not the app. Other screens' tab order: not walked.
Observation, not changed: a buyer on an open offer sees both "Withdraw offer" and "Decline".

## Phase 5 run (shim PG16, no PostGIS)
- Backend: 173 passed, 3 skipped (PostGIS/btree_gist), 1 failed: `test_roles_seed` extensions check (expected: shim skips postgis/btree_gist). ruff clean. Boundaries test passes.
- Phase 5 gate (`tests/test_avsheshsetu.py`, 4 tests) passes. Mutation check (record only the first farm) made 2 of the 4 fail, as intended.
- Frontend: tsc clean, vitest 41 passed, vite build ok.
- Viewed at 360px Marathi: labour provider "My resources" (crew card: "15 à¤®à¤œà¥à¤°à¤¾à¤‚à¤šà¤¾ à¤—à¤Ÿ", "â‚¹400 / à¤®à¤œà¥‚à¤° à¤ªà¥à¤°à¤¤à¤¿ à¤¦à¤¿à¤µà¤¸"). Also viewed at 360px Marathi (farmer, 2026-12-10): harvest-completion sheet, residue list (card, no horizontal overflow, buttons 48px), residue trace (both farms with quantities, harvest block, suggested pickup truck), declare-quantity sheet (decimal keyboard, 48px save). The dev server pair does not run Celery beat, so the outbox was drained by hand (`drain_outbox()`) before the batch appeared; in Docker beat drains every 10 s. Found and fixed: language switcher wrapped 'à¤®à¤°à¤¾à¤ à¥€' onto two lines at ~345px and the Hindi button was 43px wide. NOT yet viewed: attendance sheet, booking sheet 'how many workers' field, the five-tab nav as a screenshot, Hindi. Phase 5 screens gate stays open until those are viewed.
- One earlier full run of test_avsheshsetu under mutation took 884 s; two reproductions took 23 s and 36 s. Not reproduced; cause unknown.

## Phase 5 gate close-out (2026-12-10, commit 61b7445 + docs and one frontend fix)
- Backend suite re-run from this commit: 173 passed, 3 skipped (PostGIS/btree_gist), 1 failed: `test_postgis_and_btree_gist_created_by_migration` (shim has only plpgsql; expected; passes only under Docker). Frontend: tsc clean, vitest 41/41, vite build ok.
- Viewed at 360px, Marathi, farmer: booking sheet for a crew (field "à¤•à¤¿à¤¤à¥€ à¤®à¤œà¥‚à¤°", numeric keyboard, hint "à¤—à¤Ÿà¤¾à¤¤ 15 à¤®à¤œà¥‚à¤° à¤†à¤¹à¥‡à¤¤", review shows "10 à¤®à¤œà¥‚à¤°", â‚¹9,333.33 for 10 workers over 2 days 8 h; priced by the earlier fractional-day rule, superseded by whole-unit billing on 2026-12-11, see the Billing unit decision); attendance sheet (date + workers present, numeric; saved 8 -> plan card "10 à¤®à¤œà¥‚à¤° à¤¬à¥à¤• Â· 8 à¤µà¥à¤¯à¤•à¥à¤¤à¥€-à¤¦à¤¿à¤µà¤¸ à¤¨à¥‹à¤‚à¤¦à¤²à¥‡"); bottom nav (four tabs: à¤®à¥à¤–à¥à¤¯à¤ªà¥ƒà¤·à¥à¤ , à¤¬à¤¾à¤œà¤¾à¤°, à¤¶à¥‡à¤¤à¤•à¤¾à¤®, à¤…à¤µà¤¶à¥‡à¤·; each 86x64 px, single-line labels, no overflow). Schemes joins in Phase 6.
- Bug found by this pass and fixed: BookingSheet sent `quantity` only for storage, so every crew booking from the UI failed with "quantity required". Now sent for any non-machinery resource.
- Hindi smoke (nav + plan detail, the densest screen): no wrapped labels, no clipped text, no overflow, all controls >= 44px. Only flags: the visually hidden skip-to-content link and sr-only logo text (not visible, not a layout break). Marathi remains the full-coverage language.
- Outbox: batch creation verified with a manual drain; automatic drain unverified (VERIFY_ON_DOCKER.md step 10, unrun).
- Gate status: passed except database-level and Docker-only items (EXCLUDE constraint raw-insert test, PostGIS ordering, automatic outbox drain), which are listed in VERIFY_ON_DOCKER.md.

## Phase 5 follow-ups (2026-12-10/11)
- Backend: 181 passed, 4 skipped, 0 failed (was 173 passed, 4 skipped incl. 1 failed). New: `tests/test_money.py` (8 tests: money columns NUMERIC(12,2) in models and in information_schema, split rule with remainder to the last part, rounding, crew total 45.83 paid in 15.27 + 15.27 + 15.29 with a fourth 0.01 refused 409). The extension test now skips locally with "requires PostGIS and btree_gist - see VERIFY_ON_DOCKER.md step 2" and asserts on the real PostGIS engine. Skips: PostGIS ordering x2, EXCLUDE (btree_gist), extensions test. ruff clean.
- Timing caveat: pytest reported 36196 s (10:03:16) for this run; the system date rolled over during it, which points to the machine being suspended, not a hang, but that is unproven. The earlier 884 s outlier may be the same cause.
- Frontend: tsc clean; vitest 48 passed (7 files). New: `BookingSheet.test.tsx` (crew, storage, machinery bodies; crew/storage refuse to continue without quantity), `ResourceSheet.test.tsx` (machine, storage, crew bodies). Both mutation-checked: restoring the original bug (quantity only for storage) fails the crew test; sending `tonne` for crews fails the resource test.
- Screenshots saved as PNG: `docs/screenshots/phase5/` (8 files, index in its README): residue list, trace (two views), declare sheet, crew booking sheet, attendance sheet, harvest sheet, Hindi smoke. Gate evidence above (Phase 5 gate close-out) refers to these.

## Money, ledger and billing follow-ups (2026-12-11)
- Backend, one sitting, single calendar date (start and end timestamps both 2026-12-11; no date rollover this time): 188 passed, 4 skipped, 0 failed. ruff clean. The earlier "181 passed" run is superseded because the date rolled over mid-run. Wall-clock durations from this machine are no longer recorded: they are unreliable.
- Skips (all environmental, with reasons): PostGIS ordering x2, EXCLUDE needs btree_gist, extensions test (skips on the shim engine only).
- Frontend: tsc clean; vitest 52 passed (8 files): booking sheet (crew, storage, machinery bodies; quote request body), add-resource sheet (3 kinds), payment sheet (booking and order endpoints), locales (every seeded resource category has a name in every language; mutation-checked).
- New backend tests (tests/test_money.py, 15): whole-unit billing (56 h crew = 3 days = 12,000.00; 90 min per-hour = 2 h; 25 h per-day = 2 days), quote endpoint equals the charge, crew booking paid in three instalments through the real booking endpoints and closed exactly with a fourth 0.01 refused 409, requester/confirmed-only rules, raw-SQL overpayment refused by the database for a booking and an order, trigger keeps `amount_paid` equal to the rows on update and delete, split rule, NUMERIC(12,2) columns. Mutation check: removing the trigger fails 4 tests.
- Ledger migration: `core 0005/0006`, `kisanmandi 0003` (copies old payment rows, drops `PaymentRecord`), `khetisadhan 0007`; applied to the dev database without error.
- Bug found while viewing screens: category `transport_vehicle` showed the raw key `resourceCategories.transport_vehicle` (missing translation in all three languages). Fixed and guarded by a locale test that reads the seed migrations.
- Viewed at 360 px Marathi (PNG, `docs/screenshots/phase5-followups/`): booking review with the quote, payment sheet on a booking, booking card after an instalment. Not viewed: the Hindi version of these, and an acknowledge button (does not exist in the UI yet).
- Crew payment status: VERIFIED through the real crew booking path (declare, close exactly, 409 on the fourth, database refuses a bypassing insert). The earlier order-only claim is withdrawn in DECISIONS.md.

## Round 3 follow-ups (2026-12-11)
- Backend, one sitting, one calendar date: 195 passed, 4 skipped (same four environmental skips), 0 failed. ruff format and check clean. `makemigrations --check --dry-run`: "No changes detected".
- Frontend: tsc clean; vitest 231 passed (10 files); production build succeeds.
- Raw-key guard: i18n is strict in test mode (missing key throws, no English fallback; explicit defaultValue still allowed). `routes.i18n.test.tsx` renders every route as every role that can reach it in mr, hi and en (170 cases, with fixtures including one resource per seeded category and bookings with payments) and scans text and placeholder/aria-label/title/alt for key-shaped strings. Key sets: en/hi/mr checked in every direction. Mutation check: deleting `resourceCategories.transport_vehicle` from mr fails 13 tests, including the mr route renders. Limit: sheets that only open on a click are not opened by the route guard (their own component tests cover bodies).
- Migration proof: schema of a fresh database migrated from zero equals the forward-migrated dev database (3,389-line `pg_dump --schema-only`, empty diff); data-migration test `tests/test_ledger_migration.py` (4 legacy payment rows on 2 orders, one order with none) mutation-checked.
- Acknowledge endpoint: 5 permission tests; `amount_paid` direct-write guard (core 0007) tested for SQL, ORM update, stale save and non-zero insert.
- Hindi 360 px smoke of the payment sheet and the booking card with the paid-so-far line: no overflow, controls 48 px (PNGs in `docs/screenshots/phase5-followups/`).

## Round 4 (2026-12-11)
- Route guard now asserts presence before absence (no render error, no console.error, `<main>` + nav, heading or not-found alert, >= 20 characters). Proven by breaking one route two ways: a thrown error fails its case ("console.error during render"), a route returning null fails ("rendered (almost) no text: expected 0 >= 20"); the restored route passes. React Router's default error page is also rejected.
- Click-only sheets: all 21 sheet titles are opened in every language by clicking (fresh mount per button label; map-pin forms driven through a stubbed MapView) and each is checked for title, >= 20 characters, no raw key, title equal to the translation of its key. The last test fails if any sheet is unreached (explicit unreached list is empty). Mutation: removing `plans.attendance` from hi fails the 4 roles that reach it. Not covered: submit behaviour (3 sheets have their own body tests, English), typing and validation.
- Key-set test asserts each language has > 300 keys before comparing. `backend/scripts/verify_fresh_schema.sh` replaces the ad-hoc schema diff and refuses to compare dumps under 3,000 lines or 50 tables (floor proven by forcing the floor above the real size: exits 2, "refusing to compare"). Real run: 3,389 lines, 53 tables, IDENTICAL.
- `docs/i18n_review.md`: 552 strings per language for Marathi and Hindi, by screen, for Omkar. Quality not judged.
- Frontend: vitest 260 passed (10 files), tsc clean, build ok. Backend untouched this round (195 passed, 4 skipped on the previous run).
- Hosted PostGIS run: NOT DONE, blocked on a Supabase sign-in (see BLOCKERS.md). The four skips are unchanged.

## Proven in CI (2026-12-11): the former "still unproven" list
Evidence: GitHub Actions workflow `db-integrity`, run https://github.com/Omkar-005/AGROVERSE/actions/runs/48781325002, commit "ci: lower the sanity floor to 190", `postgis/postgis:16-3.4` service container (PostgreSQL 16.4, PostGIS 3.4, btree_gist 1.7). Counts are from the junit report in the log.
- **Full backend suite on real PostGIS: 200 passed, 0 skipped, 0 failed** (`REQUIRE_NO_SKIPS=1`, so a missing capability fails rather than skips; the four former environmental skips are now real assertions). Also in the job: `makemigrations --check`, `ruff format --check`, `ruff check`.
- **Double-booking EXCLUDE constraint: PROVEN.** `test_raw_sql_insert_of_an_overlapping_confirmed_exclusive_booking_is_rejected_by_postgres` clones a confirmed booking with a plain `INSERT ... SELECT` (no ORM, no service) and PostgreSQL rejects it; the log line: `RAW INSERT REJECTED BY DATABASE: conflicting key value violates exclusion constraint "booking_no_overlap_when_confirmed"`. A control insert with a later interval is accepted.
- **Mutation check for it (job `exclude-constraint-mutation`):** with the constraint dropped from the test database, both gate tests fail with DID NOT RAISE (`2 failed`), and the job passes only because they fail.
- **PostGIS ordering (`ST_Distance` / `ST_DWithin`): PROVEN**: both geographic tests pass on PostGIS 3.4.
- **Automatic outbox drain: PROVEN** (job `outbox-beat`): Celery worker with beat, no manual drain; the event is confirmed pending and no batch exists, then the residue batch appears 9 s after the harvest (interval 10 s). The proof script is grepped in CI to ensure it never calls `drain_outbox`.
- **Mutation check for it (job `outbox-without-beat-control`):** the same worker without beat; the proof fails ("no residue batch within 35s"), and the job passes only because it does.
- Two bugs in my own workflow were found by the first runs and fixed: `if cmd | tee` tested tee's status (needed `pipefail`), and a sanity floor set one above the real test count.
- Local Windows runs are unchanged (195 passed, 4 skipped on the shim; the skips remain on that machine only); CI is the record for these items.

## Known untested (recorded 2026-12-11, mostly CLOSED 2026-12-12)
- ~~Submit-body tests exist for only three sheets. The other 18 have no submit test.~~ **Closed**
  by `src/routes/sheets.submit.test.tsx`: 21 of 22 sheets now have their untouched-submit
  behaviour pinned. See the round 5 entry below.
- **Still open:** what happens AFTER a successful submit (toast, list refresh, the sheet closing)
  beyond the three sheets with their own component tests.
- **Still open:** typing into a field and the validation message that appears. The new file proves
  a form refuses an empty submit; it does not read the message the farmer is shown.
- **Still open:** `equipment.availability`'s submit path, recorded with its reason in
  `NOT_REACHABLE_HERE` in that file.
- **Still open:** Hindi/Marathi layout of sheets other than those captured at 360 px.

## Phase 6 round 1 (2026-12-11): yojanamitra eligibility engine
Written on branch `phase-6`. Run locally against **real PostgreSQL 16.16 with PostGIS 3.4.2 and
btree_gist 1.7** (a Linux workspace, not the Windows machine), so the four former environmental
skips are real assertions here as they are in CI.

- **Backend: 239 passed, 0 skipped, 0 failed** (200 before this phase, 39 new in
  `tests/test_yojanamitra.py`). `makemigrations --check --dry-run`: no changes. `ruff check` and
  `ruff format --check`: clean.
- **Frontend: 266 passed** (10 files), `tsc --noEmit` clean, `vite build` succeeds. The route guard
  now covers `/schemes` and `/schemes/pm_kisan` for every role that can reach them, in all three
  languages, and the declarations sheet is in the click-through list (`schemes.questionsTitle`).
- **Locale coverage is derived from Python, not hand-listed**: new tests read `questions.py` and
  `seed_schemes.py` and require every question (5 strings each), every scheme name/summary/apply
  key, and every benefit, document and unknown key, in all three languages.
- **Mutation checks, all killed:**
  - treating UNKNOWN as a pass (removing the MORE_INFO_NEEDED branch): 6 tests fail;
  - collapsing Group D / MTS into the disqualifying answer: 1 test fails;
  - letting the size rule fall back to owned area: 2 tests fail;
  - removing the family wording from one Marathi question: the family-scope locale test fails.
- **360 px Marathi check: DONE** for the three new screens, in a real Chrome against the production
  build. `scrollWidth` 360 on all three (no horizontal overflow), every interactive element at
  least 44 px tall, no console or page errors. PNGs and the measurement method are in
  `docs/screenshots/phase6/`. The five-tab nav fits with one-line Marathi labels.

### Not done in this round
- **Hindi smoke pass for the new screens.** Only Marathi was viewed at 360 px; the key-set and
  route-guard tests cover Hindi strings, but no Hindi screenshot exists.
- **Translation quality.** The 170 new strings per language were written, not reviewed by a native
  speaker. They are in `docs/i18n_review.md`'s successor scope; Omkar reviews.
- **The known-untested list above is unchanged** (submit behaviour, typing, validation).
- **Open design question**, recorded in `docs/screenshots/phase6/README.md`: each rule line shows
  its source clause as untranslated English, and a Marathi card can carry five of them.

## Phase 6 round 2 (2026-12-11): the binding display spec, and the bundle budget

Round 1 built the engine but shipped an ungrouped list. `docs/DECISIONS.md` "Phase 6 spec: scheme
recommendations (user directive, binding)" asks for three ordered groups with counts, sorting by
published benefit value then deadline, the numeric gap on a failure, a deep link to the field that
is missing, and a coverage line. That is now implemented.

- **Backend: 246 passed, 0 skipped, 0 failed** (7 new). `ruff` clean, `makemigrations --check`
  reports no changes.
- **Frontend: 270 passed**, `tsc` clean, build succeeds.
- **Every scheme is returned, grouped and ordered by the server**, so the screen cannot invent an
  order: group, then published benefit value (nulls last), then deadline (nulls last), then name.
  Tested that the groups are contiguous and in order and that a scheme with no published value
  never sorts above one with a value.
- **Coverage line** is counted from what is seeded and dated from the most recent source actually
  read, never from today; a test asserts both and that the myScheme link is present.
- **A farmer who has answered nothing has zero schemes in the eligible group** - a regression test
  for the worst possible failure of this screen.

### Bundle budget (CLAUDE.md requires this after every phase; round 1 skipped it)
Measured on the production build, gzip, which is what is transferred.

| Screen | JS + CSS | Budget |
|---|---|---|
| First load (index js + css) | 197 KB | 300 KB |
| Schemes list | 198 KB | 300 KB |
| Scheme detail | 199 KB | 300 KB |
| Any screen with the map | 242 KB | 300 KB |

Fonts: 152 KB total (Mukta Devanagari 400/600 = 126 KB, Latin 400/600 = 27 KB), against the 200 KB
first-load budget. Within budget, but `index-*.js` at 191 KB gzip is 97% of the non-map budget on
its own: the next sizeable dependency will not fit, and the chunk should be split before one is
added.

### 360 px verified in BOTH languages this round
Real Chrome, production build, `scrollWidth` exactly 360 and every interactive element >= 44 px on
all six captures, no console or page errors. Marathi and Hindi. See
`docs/screenshots/phase6/README.md`, including the two defects the captures found (plural forms,
untranslated state name) which the test suite had not.

### Still open
- Translation quality: 190 strings per language written by me, not reviewed by a native speaker.
- "Recompute on profile change and notify when an edit opens new schemes" from the binding spec is
  NOT built. The list recomputes on every load, but nothing notifies a farmer that an edit made
  them eligible for something new. This is the one part of that spec still outstanding.
- The known-untested list from round 1 is unchanged.

## Phase 6 round 3 (2026-12-11): the change notice, and the field it depends on

The last outstanding line of the binding spec - "recompute on profile change; notify when an edit
opens new schemes" - is built, and so is the field the size rules have been asking for.

- **Backend: 255 passed, 0 skipped, 0 failed** (9 new). `ruff` clean, no migration drift.
- **Frontend: 270 passed**, `tsc` clean, build succeeds.
- **How the notice works.** `SchemeEligibilitySnapshot` stores what the farmer last came out
  eligible for, because recomputing tells you the state now, not that it changed. A refresh
  compares, writes a `core.Notification` for schemes that just opened, and the list screen shows a
  banner naming them. Dismissing marks the notification read on the server, so it stays dismissed
  on another device and survives a reload.
- **The first refresh notifies nothing** - everything is new then, and a notice saying so is noise.
  Losing eligibility does not notify either; that belongs on the scheme, not in a banner.
  Mutation-checked both ways: notifying on the first run fails 5 tests, notifying on a loss fails 1.
- **core does not call into a module.** A profile edit emits `farmer.profile_updated` on the
  coordination outbox and `yojanamitra.handlers` consumes it - the project's own cross-module
  route. Tested end to end: the PATCH writes the event, the handler rebuilds the snapshot, and a
  profile deleted before the drain does not raise.
- **`operational_area` is now editable** on the profile, with its own unit, validated as a pair.
  Until this round the size rules asked for a figure no screen could supply and the list's deep
  link led to a page without the field. Tested through the API, including that an area without a
  unit is refused.

### 360 px, both languages, six captures
`scrollWidth` 360 and every interactive element >= 44 px on all of them, no console or page errors:
the grouped list, the list with the not-eligible group expanded, and the profile with the new
field, in Marathi and Hindi, plus the Marathi detail screen and declarations sheet.

### What is still not done
- **Translation quality.** ~200 strings per language written by me, not reviewed by a native
  speaker. This is the one task on the project nobody else can do.
- The round 1 known-untested list (submit behaviour, typing, validation messages) is unchanged.
- `index-*.js` is at 191 KB gzip, 97% of the non-map budget. Split it before adding a dependency.

## Phase 6 round 4 (2026-12-11): the entry chunk split, and a budget that fails the build

Round 3 recorded that `index-*.js` was 191 KB gzip, 97% of the 300 KB per-screen budget, and that
the next dependency would not fit. Measured where that went, by building each package into its own
chunk: react-dom 41 KB, zod 23 KB, i18next 17 KB, router 23 KB, react-hook-form 13 KB, tanstack
11 KB, app code 52 KB.

**zod and react-hook-form are 36 KB between them and are used only on screens with a form.** They
were in the entry chunk because several lazy routes share them, so rollup hoisted them to the
common chunk and every read-only screen paid for them. Split into `vendor-forms`, they now load
with the first form the farmer opens.

| Screen | Before | After | Budget |
|---|---|---|---|
| Read-only (scheme list, residue list, plans) | 197 KB | **163 KB** | 300 KB |
| With a form | 197 KB | 200 KB | 300 KB |
| With the map | 242 KB | 207 KB | 300 KB |
| A form and the map | 242 KB | 245 KB | 300 KB |
| Fonts, first load | 152 KB | 152 KB | 200 KB |

Headroom on the common case goes from 3 KB to 137 KB.

- **`npm run budget` now fails the build**, and it runs in CI in a new `frontend` job alongside
  typecheck, tests and build. It checks the chunks it expects are present and the build is not
  truncated BEFORE it checks any limit, because a budget check that finds no files passes
  trivially. Both paths proven by breaking them: a budget lowered below the real size exits 1, a
  missing chunk exits 2 with the chunk named.
- The CI frontend job also fails if fewer than 260 tests collect, the same guard the backend job
  has.
- Verified after the split: 270 frontend tests pass, `tsc` clean, and the five Marathi captures
  re-taken in a real Chrome render with no console or page errors.

## Phase 6 round 5 (2026-12-12): what every sheet does when submitted untouched

`routes.i18n.test.tsx` opens all 22 sheets and checks their strings; it never pressed their submit.
`sheets.submit.test.tsx` does, for every role that can reach each route, and judges the result
against a declared outcome. Three outcomes, and declaring one is a decision the author has to
make - a sheet that opens but is not declared fails the file.

| Outcome | Sheets | Meaning |
|---|---|---|
| `blocked` | 17 | the form refused; no mutating request left the app |
| `confirms` | 2 | nothing to fill in (delete a farm, buy a lot), so submitting IS the action |
| `prefilled` | 4 | opens holding valid values, so one tap is deliberate, not an accident |

The `prefilled` four were a finding, not an assumption. Running the file the first time showed
`payments.record`, `offers.counter`, `plans.attach` and `listings.placeOrder` all sending a real
body on an untouched submit - each because the sheet opens holding sensible values (the amount
still owed, the offer's own terms, the only booking there is, a quantity of one). That is good
behaviour for a farmer in a field, and it is now pinned as deliberate rather than left ambiguous.
`payments.record` recording the full outstanding amount on one tap is safe only because the
overpayment CHECK constraint sits underneath it.

- **Frontend: 284 passed** (270 before, 14 new), `tsc` clean.
- Presence before absence throughout: the route must render buttons, the sheet must open with a
  title that is declared, show real text, and expose a submit control, before any verdict.
- Mutation-checked both directions: declaring a blocked sheet as a confirm fails with "nothing was
  sent"; declaring a prefilled sheet as blocked fails with the body it actually sent.
- This file takes ~80 s of the suite's ~126 s, because every button that opens no sheet still
  waits to find out. That is the price of covering all of them and it is recorded here so nobody
  wonders later.

## Production readiness (2026-12-12)

The build was feature-complete and tested; it was not deployable. This closes that, and
`docs/DEPLOYMENT.md` is the runbook. What changed and what is proven:

### Rate limiting, which was missing entirely
`core/otp.py` already capped codes per PHONE per hour and wrong attempts per challenge. Nothing
capped a single SOURCE, so one caller could walk a list of numbers, one request each, and never
trip a limit. Per-source scopes now sit on the three unauthenticated endpoints: `otp_request`
5/min, `otp_verify` 10/min, `anon` 60/min, `user` 600/min, all configurable.

`tests/test_throttling.py` (8 tests) proves them, and proving them was the hard part:
`SimpleRateThrottle.THROTTLE_RATES` is bound to the rates dict at import, so `override_settings`
plus `api_settings.reload()` leaves the throttle using the rates the process started with - the
test passes while exercising nothing. Three rewrites of this file passed for that reason before
the cause was found. Every test now asserts the override reached the throttle before trusting any
429, and each uses its own source address so no test inherits another's tally.

### Settings that refuse to start rather than start insecurely
`config/settings/prod.py` raises on a short or default secret key, a missing or wildcard
`DJANGO_ALLOWED_HOSTS`, and a `CACHE_URL` still pointing at the per-process cache - that last one
because throttle tallies live in the cache, so a per-process cache gives every gunicorn worker
its own count and multiplies every rate limit by the worker count. HSTS, SSL redirect, secure
cookies, referrer policy and `X-Frame-Options: DENY` are set; `check --deploy` now reports no
`security.*` warning at all, where it previously reported three.

### A health endpoint that means something
`/api/v1/healthz/` touches the database and the cache and returns 503 if either fails, rather
than returning 200 because the process is up. Unauthenticated and explicitly unthrottled, because
a balancer polls it every few seconds and has no credentials.

### Deployable artefacts
Multi-stage Dockerfiles with a `prod` target: non-root user, static files collected at build
time, no build toolchain in the running image, gunicorn with worker recycling. The frontend prod
image builds the SPA and hands it to nginx, which also proxies `/api` so there is no CORS to get
wrong. `docker-compose.prod.yml` mounts no source, publishes only nginx, gives every secret a
required-with-no-default, and splits worker and beat into separate containers with beat pinned to
one replica.

### Two real schema defects found on the way
The OpenAPI schema had two different components both called `PaymentDeclare`, one silently
winning, and two endpoints generating the same `operationId`. Both fixed.

### Proven in CI, not asserted
A new `production` job: the three bad configurations above must each FAIL to start (and the job
fails if any is accepted), `check --deploy` must emit no `security.*` line, both production
images must build, and the real stack must come up and serve a healthy `/healthz`, serve the SPA,
fall back to it for client-side routes, and seed the scheme registry against a live database.

- **Backend: 269 passed, 0 skipped, 0 failed** (255 before, 14 new). `ruff` clean, no drift.
- **Frontend: 284 passed**, `tsc` clean.

### The bug CI found by booting the stack
The first run of the `production` job failed, and the reason was worth the job on its own:
`SECURE_SSL_REDIRECT` was returning **301 to the container's own health check**, which probes
over plain HTTP from inside the network. The backend would have been marked unhealthy for ever
behind any load balancer and never received a single request - while being perfectly fine. Fixed
with `SECURE_REDIRECT_EXEMPT` for the health path only, and pinned by a test that also checks
nothing else is exempt, since an exemption matching the whole site would satisfy a naive test
while disabling the redirect entirely.

Those settings tests run in a **fresh subprocess**, not by reloading the module: `CACHES` is
built in `base` from `CACHE_URL` at import time and `from .base import *` re-binds from the
module already in `sys.modules`, so an in-process reload leaves prod looking at the cache the
test process started with. Two versions of that test failed for that reason while the rule under
test was correct.

### Still not production-ready, and no amount of code fixes it
Listed in full at the end of `docs/DEPLOYMENT.md`: no SMS provider is wired (codes go to the
log), the Marathi and Hindi are unreviewed by a native speaker, there has been no penetration
test and no load test, no pilot has run, scheme data goes stale and must be re-read each season,
and nothing is backed up until someone sets up the job.

## Phase 7 (2026-12-15): defects D1-D5 from the project handbook

Found while writing the handbook and each checked against the code before fixing.

| ID | Defect | Fix | Proof |
|----|--------|-----|-------|
| D1 | A scheme with status `unknown` (MahaDBT) appeared in results, against DECISIONS.md | `schemes_queryset` returns only `active` schemes not past `recheck_before`; coverage, groups and detail all use it | `test_unknown_closed_and_stale_schemes_are_hidden_everywhere` (shows something first, then hides closed, stale and unknown); central-only coverage wording added in en/mr/hi |
| D2 | Idempotency on 5 endpoints only; none in kisanmandi | `@idempotent` on every kisanmandi POST (creates and named actions) and on document create; the client keeps one key per intent (path + payload) for `/market/` mutations, through failures and 401 retries, and drops it on success | `tests/test_kisanmandi_idempotency.py` (5), `tests/test_documents.py` replay, `lib/api.test.ts` (4; fails 3 of 4 when the feature is switched off) |
| D3 | 12 server error codes untranslated | Added to `apiErrors` in en/mr/hi | `tests/test_error_codes_translated.py` scans every raise site (floor of 40 codes first) and fails if any code lacks en, mr or hi; it failed before the fix |
| D4 | DRF field-validation messages reached the screen in English | `core/exceptions.py` adds a parallel `_codes` map; the client translates 16 safe codes via `serverValidation.*`, keeps the specific English sentence for `invalid` | `tests/test_validation_codes.py`, `lib/errors.test.ts` |
| D5 | No upload UI, no camera capture, no compression | `FilePicker` (camera via `capture`, or chooser), `lib/image.ts` (JPEG search to <300 KB), `PhotoSheet` on listings, `/documents` page for farmers; `api()` sends multipart | `lib/image.test.ts` (3), `features/market/uploads.test.tsx` (4), routes and sheets harnesses extended |

**Backend 280 passed, 0 skipped. Frontend 301 passed.** `ruff` and `tsc` clean.

### Bundle (gzip, as transferred), after the upload screens
read-only 123.1 KB, form 160.4 KB, map 167.7 KB, form + map 205.0 KB, fonts first load 152.3 KB. All within budget (300 / 200).

### Screens x width x language (viewed, not only measured)
| Screen | 360 mr | 360 hi | scrollWidth | targets under 44px |
|--------|--------|--------|-------------|--------------------|
| Documents (`/documents`) | `docs/screenshots/phase7/documents-360-mr.png` | `documents-360-hi.png` | 360 | none |
| Listing photo sheet (`/listings`, Photos) | `listing-photos-sheet-360-mr.png` | `listing-photos-sheet-360-hi.png` | 360 | none |

Not verified: a real phone camera (the `capture` attribute opens the camera only on a device),
and the canvas compression path in a browser (unit-tested through an injected encoder; the
`createImageBitmap` + `toBlob` wrapper has no test). The new Marathi and Hindi strings (12 error
messages, `serverValidation.*`, `files.*`, `photos.*`, `documents.*`, `schemes.coverageCentralOnly`)
have not been read by a native speaker.

## Phase 8 (production stack): what is and is not verified

| Item | Result |
|---|---|
| `docker compose -f docker-compose.prod.yml up`, `docker compose ps`, healthz through nginx, SPA index, `/api/` proxy, worker, beat, outbox drain | **RUN 2026-12-16** on Windows with Docker Desktop (Docker 29.10.1). All six containers healthy (db, valkey, backend, worker, beat, web); healthz `ok` through nginx; SPA index served; `/api/` proxied; worker received and finished `drain_outbox` every 10 s from beat (automatic outbox drain proven). Needed five fixes first (commits 243dd0b, c87f3e9, 98ba672, a9587bc, 8613ee1, 3a6edbe): beat could not write its schedule file; worker and beat health checks were wrong (exec form `$HOSTNAME`; no `pgrep`); `DJANGO_SECURE_SSL_REDIRECT` never reached the container and nginx overwrote `X-Forwarded-Proto`; `/app/private_media` was root-owned so every photo and document upload returned 500; `/media/` fell through to the SPA shell. |
| `scripts/smoke_prod.py` / `make smoke` | **RUN 2026-12-16 against the prod compose stack: 28/28 steps passed** (otp, register farmer and buyer, listing, photo upload and signed URL, tampered token 403, offer, order, confirm, payment, idempotent replay, document upload and signed URL, no-token 403, `/media/` 404, buyer cannot read the farmer's document, schemes list with `mahadbt_mechanization` absent). Not covered: the admin-read AuditLog row (needs an admin login, do by hand) and the machinery double-booking 409. |
| Self-service registration of `industrial_buyer` withdrawn (migration `core/0009`) | Test updated (`test_cannot_self_register_privileged_roles[industrial_buyer]`, `test_roles_endpoint_lists_only_self_service_roles`). See the run below for whether it executed here. |
| `Pillow==12.3.0` added to `requirements.txt` | Found missing while reading the photo upload path. Image build with it ran 2026-12-16 and the photo upload step of the smoke test passed. No backend test uploads a listing photo. |

### Run on 2026-12-15 (Windows, no Docker, no GDAL/PostGIS)
| Check | Result |
|---|---|
| Backend `pytest` | **NOT RUN.** `django.contrib.gis` cannot load GDAL here (`ImproperlyConfigured: Could not find the GDAL library`) and the old shim is not in the repo. The count of 280 quoted before this change is therefore not re-confirmed. The new migration `0009` and the edited tests are unexecuted here; CI on push is their first real run. |
| Backend `ruff check backend` | clean ("All checks passed!"); `ruff format --check backend` clean after formatting `tests/test_auth.py` |
| Frontend `tsc --noEmit` | clean |
| Frontend `vitest run` | 15 files, **301 tests passed**, but the run also reports **357 unhandled errors** (React Router error boundary: `TypeError: Cannot read properties of undefined (reading 'find')` x16 in the log head, and jsdom `window.open` not implemented). No frontend file was changed by this work, so these predate it, but they were not investigated and the run is not clean. |
| Frontend `vite build` | OK |
| `npm run budget` | within budget: read-only 123.1 KB, form 160.4, map 167.7, form+map 205.0 (of 300); fonts first load 152.3 KB (of 200). The script crashed on Windows (`C:\C:\...`); fixed with `fileURLToPath`. |
| `scripts/export_i18n_review.py` | regenerated: 810 strings per language; the file is byte-identical to the committed one |

## Phase 8: username + PIN sign-in (2026-12-17)
Backend: 330 passed (38 new in `tests/test_pin_login.py`), ruff clean. Guards proven by breaking them: lockout threshold disabled (lock test failed), error body made to differ for unknown user (identical-body test failed), PIN written to a log (no-leak test failed). Frontend: `tsc` clean, vitest 309 passed (5 new in `PinLogin.test.tsx`; the no-phone-field guard was proven by adding a phone field, which failed it), `vite build` OK. Bundle (gzip): form screen 207.2 KB / 300 KB, form + map 251.8 KB, fonts first load 152.3 KB / 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Sign in (username + PIN, lock message) | viewed, scrollWidth 360 | mr | `docs/screenshots/phase8/login_mr_360.png` |
| Create account (username, PIN, confirm) | viewed, scrollWidth 360 | mr | `docs/screenshots/phase8/register_mr_360.png` |
| Forgot PIN | viewed, scrollWidth 360 | mr | `docs/screenshots/phase8/forgot-pin_mr_360.png` |

Not verified: hi and desktop widths of these screens; the screenshots use a production build served by `vite preview` with the API mocked in the browser (real backend behaviour is covered by the pytest suite, not by these images); a real-phone run; Marathi/Hindi wording has not been reviewed by a native speaker; `scripts/smoke_prod.py` was edited but not run against a live stack; the demo sign-in card on the login screen is not built (the backend endpoint exists, off by default).

## Phase 8 revision: no phone, no SMS (2026-12-18)
The phone number and SMS code were removed from sign-up and sign-in at the user's request (code-style SMS from the gateway SIM was not delivered to other numbers). Sign-up is name, role, username, PIN; a platform admin resets a forgotten PIN. Supersedes the OTP rows above.

Backend: see the run recorded in the commit message; ruff clean. Frontend: `tsc` clean, vitest all passing, `vite build` OK. Bundle (gzip): form screen 206.6 KB / 300 KB, form + map 251.2 KB, fonts first load 152.3 KB / 200 KB. Guards proven by breaking them: no-phone-field (a phone label added to Register made the test fail); earlier, lockout, identical errors and PIN-in-logs.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Create account (name, role, username, PIN x2) | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/register_mr_360.png` |
| Sign in (error shown) | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/login_mr_360.png` |
| Admin PIN reset (temporary PIN shown) | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/admin-pin-reset_mr_360.png` |

Not verified: hi and desktop widths of these screens; these screenshots are a production build with the API mocked in the browser (real behaviour is covered by pytest); the forced "choose your own PIN" screen was not photographed; `scripts/smoke_prod.py` was edited but not run against a live stack; no real-phone run; Marathi/Hindi wording not reviewed by a native speaker; `create_app_admin` was not run in a real container.

## Phase 8 addition: place search and "use my location" on every map-pick step (2026-12-18)
Frontend: `tsc` clean; vitest 322 passed (8 new in `components/MapSearch.test.tsx`: request goes to Nominatim restricted to India, nothing is picked until a result is tapped, empty search sends no request, no-result and server-failure messages, GPS success, GPS refused). Guard proven by breaking it: with both empty-search checks removed the "no request for an empty search" test fails. Bundle (gzip): form screen 160.5, map screen 169.1, form + map 206.4 of 300 KB; fonts first load 152.3 of 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Farm map step with search results | viewed, scrollWidth 360, search box, search button, GPS button and results all 48px | mr | `docs/screenshots/phase8/map-search_mr_360.png` |

Not verified: a real search against the live Nominatim server (the screenshot answers it from a stub); a real GPS fix on a phone; map tiles are blocked in the sandbox so the map area is blank in the screenshot; the Leaflet attribution links stay 15px tall (library element, unchanged); hi and desktop widths; Marathi and Hindi wording not reviewed by a native speaker.

## Phase 8: profile-fed scheme matching (2026-12-19)
- ruff: All checks passed. Backend: 329 tests, 328 passed in the container; the 1 failure (`test_error_codes_translated`) is only because the container does not mount `../frontend`; re-run with the frontend mounted: 2 passed. New: `tests/test_scheme_profile_match.py`, 21 passed (each fact flips a scheme result both ways; presence guard proven by `test_presence_guard_fails_when_the_result_is_empty`).
- Frontend: `tsc --noEmit` clean; vitest 329 passed (20 files), including `ProfileMatching.test.tsx`.
- Bundle (gzip): read-only screen 123.2/300 KB, form screen 160.5/300, map 169.1/300, form+map 206.4/300, fonts 152.3/200 KB.
- **360px Marathi screens: NOT YET VIEWED.** They need the rebuilt stack and a signed-in session; to be viewed in Chrome with the demo accounts and saved under `docs/screenshots/phase8/`. Phase gate is open until then.

## Phase 8 addition: "Try a demo account" dropdown on sign-in (2026-12-19)
Shown only when the server answers `GET /auth/demo-accounts/` (404 unless `DEMO_LOGIN_ENABLED`); renders nothing otherwise. Lists the usable demo accounts by role and name, hides roles that have no screens (industrial buyer, scheme admin), and fills the username and the shared demo PIN; the person still presses Sign in. Frontend: `tsc` clean, vitest 331 passed, exit code 0 (checked by exit code, not only by the summary line). A latent test fault was found and fixed on the way: `AdminPin.test.tsx` faked the change-PIN answer as `{}`, which crashed the redirect and printed an unhandled error that a pass-count filter hid; the real endpoint returns the full user. Guard proven by breaking it: with the role filter removed, the "hides roles with no screens" test fails. Bundle gzip: form screen 160.5 of 300 KB, fonts 152.3 of 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Sign in with the demo picker, farmer chosen | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/login-demo-picker_mr_360.png` |

Not verified: against the live server (the screenshot answers the demo list from a stub); a real phone; hi and desktop widths; Marathi and Hindi wording not reviewed by a native speaker.

## Phase 8 change: one Schemes page with search (2026-12-19)
Frontend: `tsc` clean; vitest 331 passed, exit code 0 (old panel tests replaced by 7 in `features/schemes/SchemesSearch.test.tsx`: flat list sorted by usefulness, search by name and by summary in the language on screen, no-match message and recovery, distinct-question count, hidden when all answered, Marathi with no raw keys). Guard proven by breaking it: with the sort removed the ordering test fails. Home and Profile no longer render a schemes panel (confirmed on a 360px load of Home: no panel). Bundle gzip: form screen 160.5 of 300 KB, fonts 152.3 of 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Schemes page: search, questions card, flat list | viewed, scrollWidth 360, controls 44px or more after the directory link fix | mr | `docs/screenshots/phase8/schemes-search_mr_360.png` |
| Schemes page with a search typed | viewed | mr | `docs/screenshots/phase8/schemes-search-filtered_mr_360.png` |

Not verified: against the live server (API stubbed in the screenshot); a real phone; hi and desktop widths; Marathi and Hindi wording not reviewed by a native speaker; the scheme detail page's question flow was not re-walked.
## Phase 8 walkthrough log (Chrome, 2026-12-19)
- **Setup notes:** the 360px views come from a 360px-wide iframe on a local test page (http://localhost:8090, kept outside the repo), not from a real phone. Chrome would not shrink the window below 517px. App code was not changed for it.
- **Finding D-01 (original, kept):** the sign-in screen had no demo-account list. `GET /auth/demo-accounts/` returned 200 but no screen called it, so evaluators had to guess usernames. Medium, evaluator-facing only.
  - **Update:** fixed in `dddda49` ("Try a demo account" dropdown). Seen on screen after the rebuild: the dropdown lists the 9 demo accounts, and choosing one fills the username and PIN. Pressing Sign in is left to the person at the keyboard.
- **Known gap G-01:** the demo list has no platform_admin or scheme_admin account (and `industrial_buyer` has no screens). Admin sign-in is done by the user.

### Job 1 screens viewed in Chrome (demo_farmer_1, 360px frame, 2026-12-19)
Screenshots are JPEG (the extension's output format), in `docs/screenshots/phase8/`.

| Screen | Lang | Width | Result | Evidence |
|---|---|---|---|---|
| Profile: scheme questions, step 1 Land | en | 360 | PASS | `profile-scheme-questions-land-en-360.jpg` |
| Question with Yes / No / I don't know, "Asked for" line | en | 360 | PASS | `profile-scheme-question-with-dontknow-en-360.jpg` |
| Schemes for you, before change (0 likely, 5 need answers) | en | 360 | PASS | `schemes-for-you-before-change-en-360.jpg` |
| Answer "Yes" to institution-held land, Save: "Answers saved", needs-answers 5 to 4 | en | 360 | PASS | `schemes-for-you-after-institution-yes-needs-answers-en-360.jpg` |
| Same change: PM-KISAN moved to "Ruled out (1)" with reason | en | 360 | PASS | `schemes-for-you-pm-kisan-ruled-out-en-360.jpg` |
| Answer "I don't know", Save: PM-KISAN back to needs answers, Ruled out gone | en | 360 | PASS (seen on screen, no separate PNG) | n/a |
| Questions card, step chips, farm count, long question | mr | 360 | PASS | `profile-scheme-questions-land-mr-360.jpg` |
| Schemes for you, top and lower groups | mr | 360 | PASS | `schemes-for-you-top-mr-360.jpg`, `schemes-for-you-lower-mr-360.jpg` |
| Home: Schemes for you panel | mr | 360 | PASS | `home-schemes-for-you-mr-360.jpg` |

Not seen: a scheme moving INTO "May suit you" (needs all 10 answers set; covered by backend tests only). Steps 2 Family and 3 Papers were not opened in Chrome yet. Hindi not viewed. Horizontal overflow was judged by eye only (the frame is cross-origin, so no DOM measurement).

### Defects so far
| ID | Where | What happened | Severity |
|---|---|---|---|
| D-02 | Profile question, "Answered on" line | Shows a raw timestamp, `Answered on 2026-12-19T15:29:25.435514Z`, instead of a formatted date | Low |
| D-03 | Profile question help text | "Land in the name of an organisation is not eligible, even if you farm it." uses the word "eligible", against the rule that the app never says it | Low |
| D-04 | Profile, scheme-question Save | After a first tap on a radio the Save stayed greyed once; a second tap worked. Could not tell a real defect from my click landing off-target in the frame; needs a retest | Unconfirmed |
| D-05 | Browser tab | During the walkthrough the tab navigated from the frame page to the app by itself once; cause unknown (possibly user action) | Unconfirmed |

### Walkthrough restart, demo_farmer_1, 1280-wide real tab (2026-12-20)
**Important:** commit `cdadf5c` (made after the Job 1 screens above were captured) removed the "Schemes for you" panel from Home and Profile and the profile question steps; scheme matching now lives only on the Schemes page (search box, one flat list, one "Answer questions" card). The Job 1 table above therefore describes UI that no longer exists; its screenshots are kept as history only. The 360px Marathi gate must be re-done on the new Schemes page.

| Role | Screen / flow | Result | Notes (console/network) |
|---|---|---|---|
| farmer | Sign in via demo dropdown (user pressed Sign in) | PASS | session valid; one 401 on `auth/me` then `token/refresh` 200, then retry 200 (normal refresh) |
| farmer | Home | PASS | `auth/me`, `market/orders`, `farms`, `market/listings` all 200; stats 2 / 0 / 0 come from queries |
| farmer | Profile | PASS | `farmers/me`, `units` 200; no raw keys |
| farmer | Farms list + map | PASS | `farms/?page=1` 200 |
| farmer | Add farm: place search (Sinnar), pick result, pin moves, Next, save | PASS | Nominatim search 200; `POST /farms/` 201; new farm in list (2.500 acre); area input has `inputmode=decimal` |
| farmer | Add farm: "Use my current location" | PASS | pin moved after location was granted; no farm saved at that position |
| farmer | Farm Edit, boundary draw, Delete | NOT YET (Delete needs user OK) | |
| farmer | Documents | PASS (list/empty state) | `documents/` 200. Upload BLOCKED: needs a test image from the user |
| farmer | Listings (empty state, filters, List/Map) | PASS (load only) | `crops/`, `listings/` 200. Create listing, offers, lots, orders NOT YET |
| farmer | Work / Equipment find | PASS (load only) | `categories/`, `resources/` 200; "Nothing found" (no machines near this farmer) |
| farmer | Crop plans, Residue | PASS (empty states) | `plans/`, `residue/batches/` 200 |
| farmer | Schemes page (search, 11 questions card, 5 schemes) | PASS (load) | `schemes/eligibility/` 200 |

New observations (not fixed): D-06 "Add a farm" is top-right, not in the bottom third (Low). D-07 the farm place-search box showed stray text I never typed after I used "Use my current location" and reloaded (it looks like a restored draft of a reverse-geocoded place name); this also leaves a place name derived from the user's real position in localStorage (Low, unconfirmed). D-08 PM-KUSUM shows "A few answers are still missing" but there is no question the farmer can answer; the wording promises something that cannot happen (Low/Medium).
| `tests/test_auth.py` | 19 | 0 | registration, OTP single-use/attempt lock/hourly limit, login, refresh, role claim |
| `tests/test_permissions.py` | 12 | 0 | role on route, FPO-only registration, consent actions farmer-only, status writes rejected, schema served |
| `tests/test_ownership.py` | 16 | 0 | other farmer's farm is 404 on GET/PATCH/PUT/DELETE; geometry and unit validation; DB CHECKs |
| `tests/test_fpo_consent.py` | 14 | 0 | no access before consent; read vs manage; revocation immediate; history kept; re-grant |
| `tests/test_documents.py` | 8 | 0 | signed URLs, expiry, tamper, admin reason + AuditLog row, FPO never sees documents |
| `tests/test_outbox.py` | 9 | 0 | idempotent drain, retry, max attempts, handler IntegrityError is a failure |
| `tests/test_seed.py` | 1 | 0 | 100 farmers, 1 FPO, 3+2 buyers, all `is_demo_data`, idempotent, Nashik bounds |
| `tests/test_roles_seed.py` | 2 | **1** | the failure is `test_postgis_and_btree_gist_created_by_migration`: expected under the shim, which skips extensions. Must pass under **real**. |
| `tests/test_kisanmandi.py` | 17 | 0 | 1 skipped (needs PostGIS). Concurrent oversell (6 confirms of 4 units on a 10-unit listing: exactly 2 win, the rest 409), raw concurrent increments stopped by the CHECK alone, one open lot per listing under 4 concurrent contributions + direct unique-index violation, offer alternation (service and DB CHECK), named-action API, role/ownership rules |
| `tests/test_boundaries.py` | 17 | 0 | import graph + string refs + self-tests that the checker detects violations |
| `tests/test_geojson.py` | 23 | 0 | GeoJSON validation and phone normalisation |

Mutation check (shim): removing `consent_granted` from FPO access failed 4 tests; removing the owner filter failed 1; letting read-scope FPOs write failed 1. All restored.

## Other checks that ran

- `ruff check .`: clean. `ruff format`: applied.
- `manage.py check`: no issues. `makemigrations --check --dry-run`: no drift.
- `manage.py migrate` on real PostgreSQL 16.10 (shim): all migrations of `core`, `coordination`, `kisanmandi` applied, including CHECK constraints, partial unique indexes and the `round % 2` constraint.
- `manage.py spectacular --validate`: 0 errors.
- Frontend (scratch toolchain, same library versions as `package.json`): `tsc --noEmit` clean, `vitest` 10/10, `vite build` OK. Pinned Vite 8 / Vitest 5 cannot run on this machine (native binding blocked).
- **Browser run** (shimmed backend + built frontend, Chrome): registered a farmer through the UI, signed in, created a farm by clicking the map, hard-reloaded and saw it again (20.05412, 73.84403, 2.500 acre); switched to Marathi; signed in as the demo FPO admin and confirmed the FPO sees exactly the 60 consenting farmers' farms (80 farms) and none from the revoked or pending ones. Found and fixed one bug this way (register role select out of sync with form state).

## Not run

- Everything under **real** (PostGIS, extension migration, the spatial matching SQL, `make up`, `make test`).
- `test_kisanmandi.py::test_matches_are_ranked_and_explained_with_translatable_keys` (skipped: needs PostGIS spatial SQL).
- khetisadhan invariant 2 (EXCLUDE) is Phase 3.

## Bugs the Phase 2 tests found (fixed)

- `OrderViewSet.dispatch` action shadowed Django's `View.dispatch`: every request to the order endpoints returned 500. Renamed the method, kept URL `/dispatch/`.
- `select_for_update()` with `select_related` across a nullable FK is rejected by PostgreSQL; all such locks now use `of=("self",)`.

## Phase 2 browser run (shimmed backend, built frontend, Chrome)

Farmer created an onion listing by clicking the map, published it; a demo agri buyer saw it (drafts are 404 to buyers), placed a 4-quintal order; the farmer saw Confirm/Cancel (the buyer saw Cancel only), confirmed it; the timeline advanced, the history rendered in Marathi, and the API showed committed 4.000 / available 6.000. Bugs found this way and fixed: unit select out of sync with form default, missing label for the `create` order event.

## Phase 2 UI not built yet

Offers (counter/accept), procurement requirements and match results, FPO sale lots and payment declaration have working backends (tested above, except matching SQL) but **no screens yet**. No control exists for them, per the "no UI without a backend" rule's mirror image: nothing is shown that does not work.

## Frontend redesign (scratch toolchain)

`tsc` clean, `vitest` 33/33 (adds token contrast tests and role navigation), `vite build` OK. Browser (Chrome, 360px iframe, mr/en): Home, Market and order timeline viewed as farmer. **Not verified:** hi at 360px, desktop width after redesign, auth screens, the farm/listing create sheets, offers, lots, payment, requirements and match screens (match needs PostGIS), keyboard/focus pass.

## Frontend toolchain
- `frontend/` on Vite 6.4.6 + WASM overrides (see DECISIONS.md): `npm install` OK, `tsc --noEmit` exit 0, `vitest run` 4 files / 33 tests passed, `vite build` OK, all natively from `frontend/` on this machine.
- TODO (once Docker / an unrestricted machine exists): one build with the `overrides` temporarily stripped; record pass/fail here. Not yet run.
- Backend (Postgres shim, no PostGIS), re-run after the payment, seed_market and serializer changes: **144 passed, 1 expected failure** (frontend vitest: 36 passed) (`test_postgis_and_btree_gist_created_by_migration`, the shim skips extensions), **1 skipped** (PostGIS spatial matching). Run with `DJANGO_SETTINGS_MODULE=nogis_settings`; the e2e (console OTP) settings fail the OTP tests by design.

## Screens viewed (browser, 360px wide via same-origin iframe)
| Screen / path | mr | hi | en | desktop |
|---|---|---|---|---|
| Register (2 steps) | viewed; language kept after sign-up (re-tested on final build, server stores mr) | - | viewed | - |
| Home (farmer), hero furrow | viewed (furrow faint, clear of text) | viewed | - | - |
| Farms: empty, map pick, create sheet, saved | viewed | - | viewed | - |
| Listing create sheet + publish, list | viewed | - | viewed | - |
| Order sheet (buyer) + place | viewed | - | viewed | - |
| Order detail + farmer confirm | viewed | viewed | viewed | viewed |
| Home / Farms / Listings (farmer) | - | - | - | viewed (mr) |
| Offers: buyer send sheet, farmer view + counter sheet, turn alternation | counter + farmer view viewed | - | buyer send viewed | - |
| Requirements: empty, create sheet (map step + details), saved card | viewed | - | - | - |
| Requirements: "view matches" | UNRUN (needs PostGIS) | | | |
| Payment: declare sheet (buyer), seller confirm | viewed | - | - | - |
| Sale lots: FPO empty, create sheet, created lot, add-listing sheet (empty state) | viewed | - | - | - |
| Sale lots with items: FPO view (5 farmers, 36 quintal), add-listing picker, buyer view, buy whole lot, order with per-farmer lines (sums checked: 64800.00) | viewed | - | - | - |
| Match results | UNRUN (needs PostGIS) | | | |
| **Phase 4** Crop plans list (Marathi plan cards, new-plan sheet), plan detail (date, attached booking, free machinery from khetisadhan), change-harvest-date sheet with the warning, flagged booking card (red border + pill, times unchanged); provider "for my resources" card showing Reconfirm, which clears the flag | viewed | - | - | - |
| **Phase 3** Equipment find (chips, list/map toggle, near me, cards) | viewed | - | - | - |
| Phase 3 request-booking sheet (step 1 dates, step 2 review, send) -> bookings card | viewed | - | - | - |
| Phase 3 bookings: provider "for my resources" card (approve / decline), 409 conflict message naming the window | viewed (message in Marathi with localised dates) | - | viewed (empty state, tabs) | viewed (empty state; English provider profile pref also seen) |
| Phase 3 my resources, add-resource sheet (step 1, step 3 map), availability sheet; hardware Back closes the sheet | viewed | - | - | - |
Phase 3 360px findings, fixed: review step printed a US-format date (now `dateTime` in the UI language); the 409 message printed raw UTC ISO timestamps (ErrorList now formats `starts_at`/`ends_at`); a duplicate English toast appeared beside the translated error (removed); a provider saw both Decline and Cancel on a pending request (Cancel hidden when Decline is offered); Leaflet zoom buttons were 30px (now 44px, CSS). No horizontal overflow (scrollWidth == clientWidth) on Find; no control under 44px on Find except the off-screen skip link. Measured with a same-origin 360px iframe against the production build on :5174 and Django on :8001 (the original :5173/:8000 pair was left running).
**Not verified on Phase 3:** swipe-to-dismiss (no touch device; only the Back button was exercised), native datetime-local pickers (opened state is drawn by the browser), Leaflet *marker* hit area (default 25x41 px icon, under 44px wide: needs a custom icon), tab order, the storage-booking form (units/capacity hint) and Hindi/English walk of the new screens beyond empty states.
| Keyboard / focus pass (real key presses, desktop width, mr) | done for: sheet focus trap, Escape + focus return, skip link, focus ring on nav/buttons. NOT done: tab order on every screen, native date/select pickers | | | |

Found + fixed in walk-through (a): registering in Marathi reverted the UI to English after sign-up (server stored 'en'); now the chosen language is saved to the profile on register. No horizontal overflow at 360px (scrollWidth == clientWidth) on Listings.

Also fixed: `<html lang>` stayed `en` in mr/hi; now follows the UI language (src/lib/i18n.ts).

Found + fixed on the Offers screen: (1) the counter Sheet rendered inside its animated Card (fixed positioning trapped by the ancestor); Sheet now portals to <body>. (2) Sheet focus went to the Close button; now the first field. (3) `unitName` tolerates a missing unit. A stale Django process (started before the serializer change) was what made the unit show as `units.undefined`; after restart the API returns it.

Touch-target sweep (360px, farmer order page): only the toast close button was under 44px (26px); now 44px. Not yet swept on every screen (see keyboard/focus pass).
Observation, not changed: after declaring the full amount the buyer's "Record payment" button stays available; the server decides whether a second declaration is allowed.

Keyboard pass findings, fixed: (1) Tab escaped an open Sheet into the page behind (aria-modal but no trap) -> Sheet now traps Tab/Shift+Tab; verified 8 Tab presses stay inside, Escape closes and returns focus to the opener. (2) No skip link -> added `nav.skip` (mr/hi/en) + `#main`; verified Enter moves focus to main. Focus ring (3px sky outline) verified visible on nav and buttons.
Vitest: 33 passed after these changes; `vite build` OK.

## Payment rule (server-enforced; UI follows)
Partial payments are allowed. `services.declare_payment` takes a row lock on the order and refuses (409, message includes declared and remaining) any declaration that would take the declared sum above the order total; exactly the total is accepted. Orders expose `amount_declared` and `amount_remaining` (Decimal strings); the UI hides "Record payment" at remaining 0 and shows the remaining balance below that. Tests: `test_instalments_are_accepted_until_the_total_then_refused_with_409`, `test_concurrent_declarations_cannot_overshoot_the_total` (4 parallel 70.00 declarations against a 100.00 order: exactly one lands). Both pass on the shim. UI re-check of the hidden button in the browser: not yet done.

## Seeded FPO aggregation demo
`manage.py seed_market` (kisanmandi; run after `seed_demo`) creates 5 open onion listings from FPO members who granted *manage* consent, one open lot "Nashik onion lot" with 4 contributions (33 quintal), and a requirement. Idempotent; test: `tests/test_seed_market.py`. Found while viewing it: the add-to-lot picker offered listings already in an open lot (a DB-enforced no-go); the picker now excludes them.

## Manual test: match results (needs PostGIS; not verifiable on this machine)
Why unrun: matching uses `ST_DWithin` / `ST_Distance` on `geography` columns; the Windows shim stores geography as text and has no PostGIS. Automated twin: `tests/test_kisanmandi.py::test_matches_are_ranked_and_explained_with_translatable_keys` (skipped here, runs under Docker). Manual run, about two minutes, on any working PostGIS database (`make up && make seed && docker compose exec backend python manage.py seed_market`):
1. Sign in as the demo buyer, phone `9200000001` (OTP is printed in the backend log).
2. Market > My needs. The seeded requirement (onion, 40 quintal, up to 1850/quintal, Nashik, 100 km) is listed. Tap **View matches**.
3. Expected: the 5 seeded FPO onion listings (plus any other open onion listing in range) appear ranked best-first. Each card shows a 0-100 score, the component breakdown (weights sum to 1) and explanation sentences that are translated in mr / hi / en when the language switch is used (they come as `{key, params, text}`; switching language must change the sentences without refetching). Distance is in km and plausible for Nashik talukas.
4. Create a listing far away (pin it near Delhi, 77.2 E, 28.6 N): it must **not** appear for this requirement (outside the radius).
5. As a farmer, open one of your open listings' matches (`GET /api/v1/market/listings/{id}/matches/`): it lists the buyer requirements that listing would satisfy; a non-farmer gets 403.
6. Pass = steps 3 to 5 hold and the automated twin passes under `make test`. Record the date and result here.

## Frontend payload budget (standing rule: 300 KB per screen's initial load), recorded after Phase 3
Gzip sizes from `vite build`: entry `index-*.js` 167.6 KB, CSS 11.7 KB, Equipment page chunk 2.7 KB, Bookings 1.6 KB, My resources 2.4 KB, Sheet 1.3 KB; Leaflet map chunk 50.8 KB (lazy, only when a map shows). **JS+CSS for an equipment screen is about 185 KB: within budget.** The entry chunk carries all three locales and all shared code.
**Fonts (revised budget: fonts <= 200 KB on first load only; JS+CSS <= 300 KB per screen).** Before: Mukta Devanagari 400/600/700 (99/103/105 KB) plus Latin 400/600/700 = about 370 KB. After (decision of the user): two weights only (400, 600; the 600 face also answers 700/800), Latin cut to basic Latin + punctuation + rupee (13.6 + 13.8 KB), Devanagari left whole but with TrueType hinting removed (62.0 + 66.5 KB; verified identical cmap, glyph count and GSUB/GPOS lookup counts to the original, so conjunct shaping is untouched), `font-display: swap`, only the 400 weight preloaded (Latin always; Devanagari only for a returning mr/hi user), `public/sw.js` caches `/fonts/` cache-first. **Measured: Marathi/Hindi first load 156 KB of fonts, English 27 KB: under 200 KB, so the system-font fallback is not needed.** Not verified: how the unhinted font renders on cheap Android ROMs (viewed only in desktop Chrome at 360px); the service worker was built and served but its cache hit was not observed.

## Deferred (carry forward)
- **Idempotency keys cover Phase 3 endpoints only** (booking + resource + availability create). Backfill the Phase 2 mutation endpoints (orders, offers, payments, lots, requirements, listings) the next time each is touched.
- ~20 untranslated server error codes (translate as each endpoint is touched); tab order and native pickers on remaining screens; Leaflet marker hit area.

## Not verified (stated, not silent)
- Native browser pickers (`<input type="date">`, `<select>`) are unverified: their open state is drawn by the browser, is not reachable by the automation used here, and was never keyboard-operated in the pass. Their closed state and labels were viewed.
- Tab order was not walked screen by screen.

## Phase gates (as of this commit; "shim" = real PG 16, no PostGIS/btree_gist; "real" = Docker, never run)
| Phase | Gate | State |
|---|---|---|
| 1 Foundation | register, login, farm with map point, persists; other farmer blocked; FPO consent/revocation; test_boundaries | passes on shim (browser run + tests); real: unrun |
| 2 kisanmandi | no overselling under concurrent confirmation | passes on shim; matching + real run: unrun |
| 3 khetisadhan | DB refuses overlapping confirmed bookings, API 409 | **PASSED** (database part proven in CI after the user accepted it as open): API 409 naming the window, concurrent approvals and capacity pass on the shim; 360px Marathi pass done; the constraint is in the migration but the raw-insert refusal is PROVEN in CI (see "Proven in CI", run 48781325002) |
| 4 fasalmitra | harvest date change flags bookings for re-confirmation | passes on shim (backend gate test + mutation check) and viewed at 360px in Marathi end to end (plan, change date, provider reconfirm); real: unrun |
| 5 avsheshsetu | residue batch traces to harvest operation and farms | not started |
| 6 yojanamitra | every recommendation shows verdicts, source URL, verification date | not started |
| 7 Integration | Nashik onion workflow across all five modules | not started |
| 8 Hardening | clean clone runs documented steps and serves the demo | not started; never run on a clean clone |

## Language / width pass, risk-first (360px unless noted)
| Screen | mr | hi | en |
|---|---|---|---|
| Offers (buyer: two rounds, turn banner, accept -> order at agreed price, 2 x 1,700 = 3,400) | viewed earlier | viewed | viewed |
| Payment: partial instalment (20,000 of 64,800), remaining balance line, button stays | - | viewed | - |
| Payment: overpay -> 409 shown in the UI language with formatted amounts | verified (text) | verified (text) | verified (text) |
| Payment: fully paid -> "Record payment" hidden | viewed | viewed | - |
| Order dates (day first, Latin digits) | - | viewed | viewed |
Number/currency findings fixed: money printed ungrouped (`₹64800.00`) -> Indian grouping, `.00` dropped (`lib/format.ts`, string-based, unit-tested); quantities printed as `10.000` -> trimmed; dates were US `12/9/2026, 8:32 PM` in every language -> `Intl` with the UI language, `-u-nu-latn`; server business-rule errors were English-only -> `{code, params}` from the API, translated via `apiErrors.*` (30 codes converted; uncoded errors still show the server's English text, so it is a fallback, not a gap-free guarantee).
| Requirements (list, summary line with money + date) | viewed | viewed | viewed |
| Sale lots, buyer view with items (4 farmers) / empty state | - | empty state viewed | with items viewed; empty state viewed |
Also fixed: requirement needed-by printed raw ISO -> `dateOnly`; buyers saw empty open lots -> server hides lots with no contributions (test); `seed_market` crashed on re-run after an order committed stock -> shares capped at unsold quantity (regression test fails without the fix).
Desktop in a second language: Lots (buyer, with items) and Order detail (partial payment, remaining balance) viewed in **Hindi** at 1536px; no horizontal overflow (scroll width differs from viewport only by the 15px scrollbar).
Tab order: walked with real Tab presses on **one** screen (order detail, desktop, Hindi): skip link, sidebar nav, sign-out, language switch, then page actions, in visual order, no traps. The two extra stops seen belong to a browser extension (`MERLIN-FLOATING-CTA`), not the app. Other screens' tab order: not walked.
Observation, not changed: a buyer on an open offer sees both "Withdraw offer" and "Decline".

## Phase 5 run (shim PG16, no PostGIS)
- Backend: 173 passed, 3 skipped (PostGIS/btree_gist), 1 failed: `test_roles_seed` extensions check (expected: shim skips postgis/btree_gist). ruff clean. Boundaries test passes.
- Phase 5 gate (`tests/test_avsheshsetu.py`, 4 tests) passes. Mutation check (record only the first farm) made 2 of the 4 fail, as intended.
- Frontend: tsc clean, vitest 41 passed, vite build ok.
- Viewed at 360px Marathi: labour provider "My resources" (crew card: "15 मजुरांचा गट", "₹400 / मजूर प्रति दिवस"). Also viewed at 360px Marathi (farmer, 2026-12-10): harvest-completion sheet, residue list (card, no horizontal overflow, buttons 48px), residue trace (both farms with quantities, harvest block, suggested pickup truck), declare-quantity sheet (decimal keyboard, 48px save). The dev server pair does not run Celery beat, so the outbox was drained by hand (`drain_outbox()`) before the batch appeared; in Docker beat drains every 10 s. Found and fixed: language switcher wrapped 'मराठी' onto two lines at ~345px and the Hindi button was 43px wide. NOT yet viewed: attendance sheet, booking sheet 'how many workers' field, the five-tab nav as a screenshot, Hindi. Phase 5 screens gate stays open until those are viewed.
- One earlier full run of test_avsheshsetu under mutation took 884 s; two reproductions took 23 s and 36 s. Not reproduced; cause unknown.

## Phase 5 gate close-out (2026-12-10, commit 61b7445 + docs and one frontend fix)
- Backend suite re-run from this commit: 173 passed, 3 skipped (PostGIS/btree_gist), 1 failed: `test_postgis_and_btree_gist_created_by_migration` (shim has only plpgsql; expected; passes only under Docker). Frontend: tsc clean, vitest 41/41, vite build ok.
- Viewed at 360px, Marathi, farmer: booking sheet for a crew (field "किती मजूर", numeric keyboard, hint "गटात 15 मजूर आहेत", review shows "10 मजूर", ₹9,333.33 for 10 workers over 2 days 8 h; priced by the earlier fractional-day rule, superseded by whole-unit billing on 2026-12-11, see the Billing unit decision); attendance sheet (date + workers present, numeric; saved 8 -> plan card "10 मजूर बुक · 8 व्यक्ती-दिवस नोंदले"); bottom nav (four tabs: मुख्यपृष्ठ, बाजार, शेतकाम, अवशेष; each 86x64 px, single-line labels, no overflow). Schemes joins in Phase 6.
- Bug found by this pass and fixed: BookingSheet sent `quantity` only for storage, so every crew booking from the UI failed with "quantity required". Now sent for any non-machinery resource.
- Hindi smoke (nav + plan detail, the densest screen): no wrapped labels, no clipped text, no overflow, all controls >= 44px. Only flags: the visually hidden skip-to-content link and sr-only logo text (not visible, not a layout break). Marathi remains the full-coverage language.
- Outbox: batch creation verified with a manual drain; automatic drain unverified (VERIFY_ON_DOCKER.md step 10, unrun).
- Gate status: passed except database-level and Docker-only items (EXCLUDE constraint raw-insert test, PostGIS ordering, automatic outbox drain), which are listed in VERIFY_ON_DOCKER.md.

## Phase 5 follow-ups (2026-12-10/11)
- Backend: 181 passed, 4 skipped, 0 failed (was 173 passed, 4 skipped incl. 1 failed). New: `tests/test_money.py` (8 tests: money columns NUMERIC(12,2) in models and in information_schema, split rule with remainder to the last part, rounding, crew total 45.83 paid in 15.27 + 15.27 + 15.29 with a fourth 0.01 refused 409). The extension test now skips locally with "requires PostGIS and btree_gist - see VERIFY_ON_DOCKER.md step 2" and asserts on the real PostGIS engine. Skips: PostGIS ordering x2, EXCLUDE (btree_gist), extensions test. ruff clean.
- Timing caveat: pytest reported 36196 s (10:03:16) for this run; the system date rolled over during it, which points to the machine being suspended, not a hang, but that is unproven. The earlier 884 s outlier may be the same cause.
- Frontend: tsc clean; vitest 48 passed (7 files). New: `BookingSheet.test.tsx` (crew, storage, machinery bodies; crew/storage refuse to continue without quantity), `ResourceSheet.test.tsx` (machine, storage, crew bodies). Both mutation-checked: restoring the original bug (quantity only for storage) fails the crew test; sending `tonne` for crews fails the resource test.
- Screenshots saved as PNG: `docs/screenshots/phase5/` (8 files, index in its README): residue list, trace (two views), declare sheet, crew booking sheet, attendance sheet, harvest sheet, Hindi smoke. Gate evidence above (Phase 5 gate close-out) refers to these.

## Money, ledger and billing follow-ups (2026-12-11)
- Backend, one sitting, single calendar date (start and end timestamps both 2026-12-11; no date rollover this time): 188 passed, 4 skipped, 0 failed. ruff clean. The earlier "181 passed" run is superseded because the date rolled over mid-run. Wall-clock durations from this machine are no longer recorded: they are unreliable.
- Skips (all environmental, with reasons): PostGIS ordering x2, EXCLUDE needs btree_gist, extensions test (skips on the shim engine only).
- Frontend: tsc clean; vitest 52 passed (8 files): booking sheet (crew, storage, machinery bodies; quote request body), add-resource sheet (3 kinds), payment sheet (booking and order endpoints), locales (every seeded resource category has a name in every language; mutation-checked).
- New backend tests (tests/test_money.py, 15): whole-unit billing (56 h crew = 3 days = 12,000.00; 90 min per-hour = 2 h; 25 h per-day = 2 days), quote endpoint equals the charge, crew booking paid in three instalments through the real booking endpoints and closed exactly with a fourth 0.01 refused 409, requester/confirmed-only rules, raw-SQL overpayment refused by the database for a booking and an order, trigger keeps `amount_paid` equal to the rows on update and delete, split rule, NUMERIC(12,2) columns. Mutation check: removing the trigger fails 4 tests.
- Ledger migration: `core 0005/0006`, `kisanmandi 0003` (copies old payment rows, drops `PaymentRecord`), `khetisadhan 0007`; applied to the dev database without error.
- Bug found while viewing screens: category `transport_vehicle` showed the raw key `resourceCategories.transport_vehicle` (missing translation in all three languages). Fixed and guarded by a locale test that reads the seed migrations.
- Viewed at 360 px Marathi (PNG, `docs/screenshots/phase5-followups/`): booking review with the quote, payment sheet on a booking, booking card after an instalment. Not viewed: the Hindi version of these, and an acknowledge button (does not exist in the UI yet).
- Crew payment status: VERIFIED through the real crew booking path (declare, close exactly, 409 on the fourth, database refuses a bypassing insert). The earlier order-only claim is withdrawn in DECISIONS.md.

## Round 3 follow-ups (2026-12-11)
- Backend, one sitting, one calendar date: 195 passed, 4 skipped (same four environmental skips), 0 failed. ruff format and check clean. `makemigrations --check --dry-run`: "No changes detected".
- Frontend: tsc clean; vitest 231 passed (10 files); production build succeeds.
- Raw-key guard: i18n is strict in test mode (missing key throws, no English fallback; explicit defaultValue still allowed). `routes.i18n.test.tsx` renders every route as every role that can reach it in mr, hi and en (170 cases, with fixtures including one resource per seeded category and bookings with payments) and scans text and placeholder/aria-label/title/alt for key-shaped strings. Key sets: en/hi/mr checked in every direction. Mutation check: deleting `resourceCategories.transport_vehicle` from mr fails 13 tests, including the mr route renders. Limit: sheets that only open on a click are not opened by the route guard (their own component tests cover bodies).
- Migration proof: schema of a fresh database migrated from zero equals the forward-migrated dev database (3,389-line `pg_dump --schema-only`, empty diff); data-migration test `tests/test_ledger_migration.py` (4 legacy payment rows on 2 orders, one order with none) mutation-checked.
- Acknowledge endpoint: 5 permission tests; `amount_paid` direct-write guard (core 0007) tested for SQL, ORM update, stale save and non-zero insert.
- Hindi 360 px smoke of the payment sheet and the booking card with the paid-so-far line: no overflow, controls 48 px (PNGs in `docs/screenshots/phase5-followups/`).

## Round 4 (2026-12-11)
- Route guard now asserts presence before absence (no render error, no console.error, `<main>` + nav, heading or not-found alert, >= 20 characters). Proven by breaking one route two ways: a thrown error fails its case ("console.error during render"), a route returning null fails ("rendered (almost) no text: expected 0 >= 20"); the restored route passes. React Router's default error page is also rejected.
- Click-only sheets: all 21 sheet titles are opened in every language by clicking (fresh mount per button label; map-pin forms driven through a stubbed MapView) and each is checked for title, >= 20 characters, no raw key, title equal to the translation of its key. The last test fails if any sheet is unreached (explicit unreached list is empty). Mutation: removing `plans.attendance` from hi fails the 4 roles that reach it. Not covered: submit behaviour (3 sheets have their own body tests, English), typing and validation.
- Key-set test asserts each language has > 300 keys before comparing. `backend/scripts/verify_fresh_schema.sh` replaces the ad-hoc schema diff and refuses to compare dumps under 3,000 lines or 50 tables (floor proven by forcing the floor above the real size: exits 2, "refusing to compare"). Real run: 3,389 lines, 53 tables, IDENTICAL.
- `docs/i18n_review.md`: 552 strings per language for Marathi and Hindi, by screen, for Omkar. Quality not judged.
- Frontend: vitest 260 passed (10 files), tsc clean, build ok. Backend untouched this round (195 passed, 4 skipped on the previous run).
- Hosted PostGIS run: NOT DONE, blocked on a Supabase sign-in (see BLOCKERS.md). The four skips are unchanged.

## Proven in CI (2026-12-11): the former "still unproven" list
Evidence: GitHub Actions workflow `db-integrity`, run https://github.com/Omkar-005/AGROVERSE/actions/runs/48781325002, commit "ci: lower the sanity floor to 190", `postgis/postgis:16-3.4` service container (PostgreSQL 16.4, PostGIS 3.4, btree_gist 1.7). Counts are from the junit report in the log.
- **Full backend suite on real PostGIS: 200 passed, 0 skipped, 0 failed** (`REQUIRE_NO_SKIPS=1`, so a missing capability fails rather than skips; the four former environmental skips are now real assertions). Also in the job: `makemigrations --check`, `ruff format --check`, `ruff check`.
- **Double-booking EXCLUDE constraint: PROVEN.** `test_raw_sql_insert_of_an_overlapping_confirmed_exclusive_booking_is_rejected_by_postgres` clones a confirmed booking with a plain `INSERT ... SELECT` (no ORM, no service) and PostgreSQL rejects it; the log line: `RAW INSERT REJECTED BY DATABASE: conflicting key value violates exclusion constraint "booking_no_overlap_when_confirmed"`. A control insert with a later interval is accepted.
- **Mutation check for it (job `exclude-constraint-mutation`):** with the constraint dropped from the test database, both gate tests fail with DID NOT RAISE (`2 failed`), and the job passes only because they fail.
- **PostGIS ordering (`ST_Distance` / `ST_DWithin`): PROVEN**: both geographic tests pass on PostGIS 3.4.
- **Automatic outbox drain: PROVEN** (job `outbox-beat`): Celery worker with beat, no manual drain; the event is confirmed pending and no batch exists, then the residue batch appears 9 s after the harvest (interval 10 s). The proof script is grepped in CI to ensure it never calls `drain_outbox`.
- **Mutation check for it (job `outbox-without-beat-control`):** the same worker without beat; the proof fails ("no residue batch within 35s"), and the job passes only because it does.
- Two bugs in my own workflow were found by the first runs and fixed: `if cmd | tee` tested tee's status (needed `pipefail`), and a sanity floor set one above the real test count.
- Local Windows runs are unchanged (195 passed, 4 skipped on the shim; the skips remain on that machine only); CI is the record for these items.

## Known untested (recorded 2026-12-11, mostly CLOSED 2026-12-12)
- ~~Submit-body tests exist for only three sheets. The other 18 have no submit test.~~ **Closed**
  by `src/routes/sheets.submit.test.tsx`: 21 of 22 sheets now have their untouched-submit
  behaviour pinned. See the round 5 entry below.
- **Still open:** what happens AFTER a successful submit (toast, list refresh, the sheet closing)
  beyond the three sheets with their own component tests.
- **Still open:** typing into a field and the validation message that appears. The new file proves
  a form refuses an empty submit; it does not read the message the farmer is shown.
- **Still open:** `equipment.availability`'s submit path, recorded with its reason in
  `NOT_REACHABLE_HERE` in that file.
- **Still open:** Hindi/Marathi layout of sheets other than those captured at 360 px.

## Phase 6 round 1 (2026-12-11): yojanamitra eligibility engine
Written on branch `phase-6`. Run locally against **real PostgreSQL 16.16 with PostGIS 3.4.2 and
btree_gist 1.7** (a Linux workspace, not the Windows machine), so the four former environmental
skips are real assertions here as they are in CI.

- **Backend: 239 passed, 0 skipped, 0 failed** (200 before this phase, 39 new in
  `tests/test_yojanamitra.py`). `makemigrations --check --dry-run`: no changes. `ruff check` and
  `ruff format --check`: clean.
- **Frontend: 266 passed** (10 files), `tsc --noEmit` clean, `vite build` succeeds. The route guard
  now covers `/schemes` and `/schemes/pm_kisan` for every role that can reach them, in all three
  languages, and the declarations sheet is in the click-through list (`schemes.questionsTitle`).
- **Locale coverage is derived from Python, not hand-listed**: new tests read `questions.py` and
  `seed_schemes.py` and require every question (5 strings each), every scheme name/summary/apply
  key, and every benefit, document and unknown key, in all three languages.
- **Mutation checks, all killed:**
  - treating UNKNOWN as a pass (removing the MORE_INFO_NEEDED branch): 6 tests fail;
  - collapsing Group D / MTS into the disqualifying answer: 1 test fails;
  - letting the size rule fall back to owned area: 2 tests fail;
  - removing the family wording from one Marathi question: the family-scope locale test fails.
- **360 px Marathi check: DONE** for the three new screens, in a real Chrome against the production
  build. `scrollWidth` 360 on all three (no horizontal overflow), every interactive element at
  least 44 px tall, no console or page errors. PNGs and the measurement method are in
  `docs/screenshots/phase6/`. The five-tab nav fits with one-line Marathi labels.

### Not done in this round
- **Hindi smoke pass for the new screens.** Only Marathi was viewed at 360 px; the key-set and
  route-guard tests cover Hindi strings, but no Hindi screenshot exists.
- **Translation quality.** The 170 new strings per language were written, not reviewed by a native
  speaker. They are in `docs/i18n_review.md`'s successor scope; Omkar reviews.
- **The known-untested list above is unchanged** (submit behaviour, typing, validation).
- **Open design question**, recorded in `docs/screenshots/phase6/README.md`: each rule line shows
  its source clause as untranslated English, and a Marathi card can carry five of them.

## Phase 6 round 2 (2026-12-11): the binding display spec, and the bundle budget

Round 1 built the engine but shipped an ungrouped list. `docs/DECISIONS.md` "Phase 6 spec: scheme
recommendations (user directive, binding)" asks for three ordered groups with counts, sorting by
published benefit value then deadline, the numeric gap on a failure, a deep link to the field that
is missing, and a coverage line. That is now implemented.

- **Backend: 246 passed, 0 skipped, 0 failed** (7 new). `ruff` clean, `makemigrations --check`
  reports no changes.
- **Frontend: 270 passed**, `tsc` clean, build succeeds.
- **Every scheme is returned, grouped and ordered by the server**, so the screen cannot invent an
  order: group, then published benefit value (nulls last), then deadline (nulls last), then name.
  Tested that the groups are contiguous and in order and that a scheme with no published value
  never sorts above one with a value.
- **Coverage line** is counted from what is seeded and dated from the most recent source actually
  read, never from today; a test asserts both and that the myScheme link is present.
- **A farmer who has answered nothing has zero schemes in the eligible group** - a regression test
  for the worst possible failure of this screen.

### Bundle budget (CLAUDE.md requires this after every phase; round 1 skipped it)
Measured on the production build, gzip, which is what is transferred.

| Screen | JS + CSS | Budget |
|---|---|---|
| First load (index js + css) | 197 KB | 300 KB |
| Schemes list | 198 KB | 300 KB |
| Scheme detail | 199 KB | 300 KB |
| Any screen with the map | 242 KB | 300 KB |

Fonts: 152 KB total (Mukta Devanagari 400/600 = 126 KB, Latin 400/600 = 27 KB), against the 200 KB
first-load budget. Within budget, but `index-*.js` at 191 KB gzip is 97% of the non-map budget on
its own: the next sizeable dependency will not fit, and the chunk should be split before one is
added.

### 360 px verified in BOTH languages this round
Real Chrome, production build, `scrollWidth` exactly 360 and every interactive element >= 44 px on
all six captures, no console or page errors. Marathi and Hindi. See
`docs/screenshots/phase6/README.md`, including the two defects the captures found (plural forms,
untranslated state name) which the test suite had not.

### Still open
- Translation quality: 190 strings per language written by me, not reviewed by a native speaker.
- "Recompute on profile change and notify when an edit opens new schemes" from the binding spec is
  NOT built. The list recomputes on every load, but nothing notifies a farmer that an edit made
  them eligible for something new. This is the one part of that spec still outstanding.
- The known-untested list from round 1 is unchanged.

## Phase 6 round 3 (2026-12-11): the change notice, and the field it depends on

The last outstanding line of the binding spec - "recompute on profile change; notify when an edit
opens new schemes" - is built, and so is the field the size rules have been asking for.

- **Backend: 255 passed, 0 skipped, 0 failed** (9 new). `ruff` clean, no migration drift.
- **Frontend: 270 passed**, `tsc` clean, build succeeds.
- **How the notice works.** `SchemeEligibilitySnapshot` stores what the farmer last came out
  eligible for, because recomputing tells you the state now, not that it changed. A refresh
  compares, writes a `core.Notification` for schemes that just opened, and the list screen shows a
  banner naming them. Dismissing marks the notification read on the server, so it stays dismissed
  on another device and survives a reload.
- **The first refresh notifies nothing** - everything is new then, and a notice saying so is noise.
  Losing eligibility does not notify either; that belongs on the scheme, not in a banner.
  Mutation-checked both ways: notifying on the first run fails 5 tests, notifying on a loss fails 1.
- **core does not call into a module.** A profile edit emits `farmer.profile_updated` on the
  coordination outbox and `yojanamitra.handlers` consumes it - the project's own cross-module
  route. Tested end to end: the PATCH writes the event, the handler rebuilds the snapshot, and a
  profile deleted before the drain does not raise.
- **`operational_area` is now editable** on the profile, with its own unit, validated as a pair.
  Until this round the size rules asked for a figure no screen could supply and the list's deep
  link led to a page without the field. Tested through the API, including that an area without a
  unit is refused.

### 360 px, both languages, six captures
`scrollWidth` 360 and every interactive element >= 44 px on all of them, no console or page errors:
the grouped list, the list with the not-eligible group expanded, and the profile with the new
field, in Marathi and Hindi, plus the Marathi detail screen and declarations sheet.

### What is still not done
- **Translation quality.** ~200 strings per language written by me, not reviewed by a native
  speaker. This is the one task on the project nobody else can do.
- The round 1 known-untested list (submit behaviour, typing, validation messages) is unchanged.
- `index-*.js` is at 191 KB gzip, 97% of the non-map budget. Split it before adding a dependency.

## Phase 6 round 4 (2026-12-11): the entry chunk split, and a budget that fails the build

Round 3 recorded that `index-*.js` was 191 KB gzip, 97% of the 300 KB per-screen budget, and that
the next dependency would not fit. Measured where that went, by building each package into its own
chunk: react-dom 41 KB, zod 23 KB, i18next 17 KB, router 23 KB, react-hook-form 13 KB, tanstack
11 KB, app code 52 KB.

**zod and react-hook-form are 36 KB between them and are used only on screens with a form.** They
were in the entry chunk because several lazy routes share them, so rollup hoisted them to the
common chunk and every read-only screen paid for them. Split into `vendor-forms`, they now load
with the first form the farmer opens.

| Screen | Before | After | Budget |
|---|---|---|---|
| Read-only (scheme list, residue list, plans) | 197 KB | **163 KB** | 300 KB |
| With a form | 197 KB | 200 KB | 300 KB |
| With the map | 242 KB | 207 KB | 300 KB |
| A form and the map | 242 KB | 245 KB | 300 KB |
| Fonts, first load | 152 KB | 152 KB | 200 KB |

Headroom on the common case goes from 3 KB to 137 KB.

- **`npm run budget` now fails the build**, and it runs in CI in a new `frontend` job alongside
  typecheck, tests and build. It checks the chunks it expects are present and the build is not
  truncated BEFORE it checks any limit, because a budget check that finds no files passes
  trivially. Both paths proven by breaking them: a budget lowered below the real size exits 1, a
  missing chunk exits 2 with the chunk named.
- The CI frontend job also fails if fewer than 260 tests collect, the same guard the backend job
  has.
- Verified after the split: 270 frontend tests pass, `tsc` clean, and the five Marathi captures
  re-taken in a real Chrome render with no console or page errors.

## Phase 6 round 5 (2026-12-12): what every sheet does when submitted untouched

`routes.i18n.test.tsx` opens all 22 sheets and checks their strings; it never pressed their submit.
`sheets.submit.test.tsx` does, for every role that can reach each route, and judges the result
against a declared outcome. Three outcomes, and declaring one is a decision the author has to
make - a sheet that opens but is not declared fails the file.

| Outcome | Sheets | Meaning |
|---|---|---|
| `blocked` | 17 | the form refused; no mutating request left the app |
| `confirms` | 2 | nothing to fill in (delete a farm, buy a lot), so submitting IS the action |
| `prefilled` | 4 | opens holding valid values, so one tap is deliberate, not an accident |

The `prefilled` four were a finding, not an assumption. Running the file the first time showed
`payments.record`, `offers.counter`, `plans.attach` and `listings.placeOrder` all sending a real
body on an untouched submit - each because the sheet opens holding sensible values (the amount
still owed, the offer's own terms, the only booking there is, a quantity of one). That is good
behaviour for a farmer in a field, and it is now pinned as deliberate rather than left ambiguous.
`payments.record` recording the full outstanding amount on one tap is safe only because the
overpayment CHECK constraint sits underneath it.

- **Frontend: 284 passed** (270 before, 14 new), `tsc` clean.
- Presence before absence throughout: the route must render buttons, the sheet must open with a
  title that is declared, show real text, and expose a submit control, before any verdict.
- Mutation-checked both directions: declaring a blocked sheet as a confirm fails with "nothing was
  sent"; declaring a prefilled sheet as blocked fails with the body it actually sent.
- This file takes ~80 s of the suite's ~126 s, because every button that opens no sheet still
  waits to find out. That is the price of covering all of them and it is recorded here so nobody
  wonders later.

## Production readiness (2026-12-12)

The build was feature-complete and tested; it was not deployable. This closes that, and
`docs/DEPLOYMENT.md` is the runbook. What changed and what is proven:

### Rate limiting, which was missing entirely
`core/otp.py` already capped codes per PHONE per hour and wrong attempts per challenge. Nothing
capped a single SOURCE, so one caller could walk a list of numbers, one request each, and never
trip a limit. Per-source scopes now sit on the three unauthenticated endpoints: `otp_request`
5/min, `otp_verify` 10/min, `anon` 60/min, `user` 600/min, all configurable.

`tests/test_throttling.py` (8 tests) proves them, and proving them was the hard part:
`SimpleRateThrottle.THROTTLE_RATES` is bound to the rates dict at import, so `override_settings`
plus `api_settings.reload()` leaves the throttle using the rates the process started with - the
test passes while exercising nothing. Three rewrites of this file passed for that reason before
the cause was found. Every test now asserts the override reached the throttle before trusting any
429, and each uses its own source address so no test inherits another's tally.

### Settings that refuse to start rather than start insecurely
`config/settings/prod.py` raises on a short or default secret key, a missing or wildcard
`DJANGO_ALLOWED_HOSTS`, and a `CACHE_URL` still pointing at the per-process cache - that last one
because throttle tallies live in the cache, so a per-process cache gives every gunicorn worker
its own count and multiplies every rate limit by the worker count. HSTS, SSL redirect, secure
cookies, referrer policy and `X-Frame-Options: DENY` are set; `check --deploy` now reports no
`security.*` warning at all, where it previously reported three.

### A health endpoint that means something
`/api/v1/healthz/` touches the database and the cache and returns 503 if either fails, rather
than returning 200 because the process is up. Unauthenticated and explicitly unthrottled, because
a balancer polls it every few seconds and has no credentials.

### Deployable artefacts
Multi-stage Dockerfiles with a `prod` target: non-root user, static files collected at build
time, no build toolchain in the running image, gunicorn with worker recycling. The frontend prod
image builds the SPA and hands it to nginx, which also proxies `/api` so there is no CORS to get
wrong. `docker-compose.prod.yml` mounts no source, publishes only nginx, gives every secret a
required-with-no-default, and splits worker and beat into separate containers with beat pinned to
one replica.

### Two real schema defects found on the way
The OpenAPI schema had two different components both called `PaymentDeclare`, one silently
winning, and two endpoints generating the same `operationId`. Both fixed.

### Proven in CI, not asserted
A new `production` job: the three bad configurations above must each FAIL to start (and the job
fails if any is accepted), `check --deploy` must emit no `security.*` line, both production
images must build, and the real stack must come up and serve a healthy `/healthz`, serve the SPA,
fall back to it for client-side routes, and seed the scheme registry against a live database.

- **Backend: 269 passed, 0 skipped, 0 failed** (255 before, 14 new). `ruff` clean, no drift.
- **Frontend: 284 passed**, `tsc` clean.

### The bug CI found by booting the stack
The first run of the `production` job failed, and the reason was worth the job on its own:
`SECURE_SSL_REDIRECT` was returning **301 to the container's own health check**, which probes
over plain HTTP from inside the network. The backend would have been marked unhealthy for ever
behind any load balancer and never received a single request - while being perfectly fine. Fixed
with `SECURE_REDIRECT_EXEMPT` for the health path only, and pinned by a test that also checks
nothing else is exempt, since an exemption matching the whole site would satisfy a naive test
while disabling the redirect entirely.

Those settings tests run in a **fresh subprocess**, not by reloading the module: `CACHES` is
built in `base` from `CACHE_URL` at import time and `from .base import *` re-binds from the
module already in `sys.modules`, so an in-process reload leaves prod looking at the cache the
test process started with. Two versions of that test failed for that reason while the rule under
test was correct.

### Still not production-ready, and no amount of code fixes it
Listed in full at the end of `docs/DEPLOYMENT.md`: no SMS provider is wired (codes go to the
log), the Marathi and Hindi are unreviewed by a native speaker, there has been no penetration
test and no load test, no pilot has run, scheme data goes stale and must be re-read each season,
and nothing is backed up until someone sets up the job.

## Phase 7 (2026-12-15): defects D1-D5 from the project handbook

Found while writing the handbook and each checked against the code before fixing.

| ID | Defect | Fix | Proof |
|----|--------|-----|-------|
| D1 | A scheme with status `unknown` (MahaDBT) appeared in results, against DECISIONS.md | `schemes_queryset` returns only `active` schemes not past `recheck_before`; coverage, groups and detail all use it | `test_unknown_closed_and_stale_schemes_are_hidden_everywhere` (shows something first, then hides closed, stale and unknown); central-only coverage wording added in en/mr/hi |
| D2 | Idempotency on 5 endpoints only; none in kisanmandi | `@idempotent` on every kisanmandi POST (creates and named actions) and on document create; the client keeps one key per intent (path + payload) for `/market/` mutations, through failures and 401 retries, and drops it on success | `tests/test_kisanmandi_idempotency.py` (5), `tests/test_documents.py` replay, `lib/api.test.ts` (4; fails 3 of 4 when the feature is switched off) |
| D3 | 12 server error codes untranslated | Added to `apiErrors` in en/mr/hi | `tests/test_error_codes_translated.py` scans every raise site (floor of 40 codes first) and fails if any code lacks en, mr or hi; it failed before the fix |
| D4 | DRF field-validation messages reached the screen in English | `core/exceptions.py` adds a parallel `_codes` map; the client translates 16 safe codes via `serverValidation.*`, keeps the specific English sentence for `invalid` | `tests/test_validation_codes.py`, `lib/errors.test.ts` |
| D5 | No upload UI, no camera capture, no compression | `FilePicker` (camera via `capture`, or chooser), `lib/image.ts` (JPEG search to <300 KB), `PhotoSheet` on listings, `/documents` page for farmers; `api()` sends multipart | `lib/image.test.ts` (3), `features/market/uploads.test.tsx` (4), routes and sheets harnesses extended |

**Backend 280 passed, 0 skipped. Frontend 301 passed.** `ruff` and `tsc` clean.

### Bundle (gzip, as transferred), after the upload screens
read-only 123.1 KB, form 160.4 KB, map 167.7 KB, form + map 205.0 KB, fonts first load 152.3 KB. All within budget (300 / 200).

### Screens x width x language (viewed, not only measured)
| Screen | 360 mr | 360 hi | scrollWidth | targets under 44px |
|--------|--------|--------|-------------|--------------------|
| Documents (`/documents`) | `docs/screenshots/phase7/documents-360-mr.png` | `documents-360-hi.png` | 360 | none |
| Listing photo sheet (`/listings`, Photos) | `listing-photos-sheet-360-mr.png` | `listing-photos-sheet-360-hi.png` | 360 | none |

Not verified: a real phone camera (the `capture` attribute opens the camera only on a device),
and the canvas compression path in a browser (unit-tested through an injected encoder; the
`createImageBitmap` + `toBlob` wrapper has no test). The new Marathi and Hindi strings (12 error
messages, `serverValidation.*`, `files.*`, `photos.*`, `documents.*`, `schemes.coverageCentralOnly`)
have not been read by a native speaker.

## Phase 8 (production stack): what is and is not verified

| Item | Result |
|---|---|
| `docker compose -f docker-compose.prod.yml up`, `docker compose ps`, healthz through nginx, SPA index, `/api/` proxy, worker, beat, outbox drain | **RUN 2026-12-16** on Windows with Docker Desktop (Docker 29.10.1). All six containers healthy (db, valkey, backend, worker, beat, web); healthz `ok` through nginx; SPA index served; `/api/` proxied; worker received and finished `drain_outbox` every 10 s from beat (automatic outbox drain proven). Needed five fixes first (commits 243dd0b, c87f3e9, 98ba672, a9587bc, 8613ee1, 3a6edbe): beat could not write its schedule file; worker and beat health checks were wrong (exec form `$HOSTNAME`; no `pgrep`); `DJANGO_SECURE_SSL_REDIRECT` never reached the container and nginx overwrote `X-Forwarded-Proto`; `/app/private_media` was root-owned so every photo and document upload returned 500; `/media/` fell through to the SPA shell. |
| `scripts/smoke_prod.py` / `make smoke` | **RUN 2026-12-16 against the prod compose stack: 28/28 steps passed** (otp, register farmer and buyer, listing, photo upload and signed URL, tampered token 403, offer, order, confirm, payment, idempotent replay, document upload and signed URL, no-token 403, `/media/` 404, buyer cannot read the farmer's document, schemes list with `mahadbt_mechanization` absent). Not covered: the admin-read AuditLog row (needs an admin login, do by hand) and the machinery double-booking 409. |
| Self-service registration of `industrial_buyer` withdrawn (migration `core/0009`) | Test updated (`test_cannot_self_register_privileged_roles[industrial_buyer]`, `test_roles_endpoint_lists_only_self_service_roles`). See the run below for whether it executed here. |
| `Pillow==12.3.0` added to `requirements.txt` | Found missing while reading the photo upload path. Image build with it ran 2026-12-16 and the photo upload step of the smoke test passed. No backend test uploads a listing photo. |

### Run on 2026-12-15 (Windows, no Docker, no GDAL/PostGIS)
| Check | Result |
|---|---|
| Backend `pytest` | **NOT RUN.** `django.contrib.gis` cannot load GDAL here (`ImproperlyConfigured: Could not find the GDAL library`) and the old shim is not in the repo. The count of 280 quoted before this change is therefore not re-confirmed. The new migration `0009` and the edited tests are unexecuted here; CI on push is their first real run. |
| Backend `ruff check backend` | clean ("All checks passed!"); `ruff format --check backend` clean after formatting `tests/test_auth.py` |
| Frontend `tsc --noEmit` | clean |
| Frontend `vitest run` | 15 files, **301 tests passed**, but the run also reports **357 unhandled errors** (React Router error boundary: `TypeError: Cannot read properties of undefined (reading 'find')` x16 in the log head, and jsdom `window.open` not implemented). No frontend file was changed by this work, so these predate it, but they were not investigated and the run is not clean. |
| Frontend `vite build` | OK |
| `npm run budget` | within budget: read-only 123.1 KB, form 160.4, map 167.7, form+map 205.0 (of 300); fonts first load 152.3 KB (of 200). The script crashed on Windows (`C:\C:\...`); fixed with `fileURLToPath`. |
| `scripts/export_i18n_review.py` | regenerated: 810 strings per language; the file is byte-identical to the committed one |

## Phase 8: username + PIN sign-in (2026-12-17)
Backend: 330 passed (38 new in `tests/test_pin_login.py`), ruff clean. Guards proven by breaking them: lockout threshold disabled (lock test failed), error body made to differ for unknown user (identical-body test failed), PIN written to a log (no-leak test failed). Frontend: `tsc` clean, vitest 309 passed (5 new in `PinLogin.test.tsx`; the no-phone-field guard was proven by adding a phone field, which failed it), `vite build` OK. Bundle (gzip): form screen 207.2 KB / 300 KB, form + map 251.8 KB, fonts first load 152.3 KB / 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Sign in (username + PIN, lock message) | viewed, scrollWidth 360 | mr | `docs/screenshots/phase8/login_mr_360.png` |
| Create account (username, PIN, confirm) | viewed, scrollWidth 360 | mr | `docs/screenshots/phase8/register_mr_360.png` |
| Forgot PIN | viewed, scrollWidth 360 | mr | `docs/screenshots/phase8/forgot-pin_mr_360.png` |

Not verified: hi and desktop widths of these screens; the screenshots use a production build served by `vite preview` with the API mocked in the browser (real backend behaviour is covered by the pytest suite, not by these images); a real-phone run; Marathi/Hindi wording has not been reviewed by a native speaker; `scripts/smoke_prod.py` was edited but not run against a live stack; the demo sign-in card on the login screen is not built (the backend endpoint exists, off by default).

## Phase 8 revision: no phone, no SMS (2026-12-18)
The phone number and SMS code were removed from sign-up and sign-in at the user's request (code-style SMS from the gateway SIM was not delivered to other numbers). Sign-up is name, role, username, PIN; a platform admin resets a forgotten PIN. Supersedes the OTP rows above.

Backend: see the run recorded in the commit message; ruff clean. Frontend: `tsc` clean, vitest all passing, `vite build` OK. Bundle (gzip): form screen 206.6 KB / 300 KB, form + map 251.2 KB, fonts first load 152.3 KB / 200 KB. Guards proven by breaking them: no-phone-field (a phone label added to Register made the test fail); earlier, lockout, identical errors and PIN-in-logs.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Create account (name, role, username, PIN x2) | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/register_mr_360.png` |
| Sign in (error shown) | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/login_mr_360.png` |
| Admin PIN reset (temporary PIN shown) | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/admin-pin-reset_mr_360.png` |

Not verified: hi and desktop widths of these screens; these screenshots are a production build with the API mocked in the browser (real behaviour is covered by pytest); the forced "choose your own PIN" screen was not photographed; `scripts/smoke_prod.py` was edited but not run against a live stack; no real-phone run; Marathi/Hindi wording not reviewed by a native speaker; `create_app_admin` was not run in a real container.

## Phase 8 addition: place search and "use my location" on every map-pick step (2026-12-18)
Frontend: `tsc` clean; vitest 322 passed (8 new in `components/MapSearch.test.tsx`: request goes to Nominatim restricted to India, nothing is picked until a result is tapped, empty search sends no request, no-result and server-failure messages, GPS success, GPS refused). Guard proven by breaking it: with both empty-search checks removed the "no request for an empty search" test fails. Bundle (gzip): form screen 160.5, map screen 169.1, form + map 206.4 of 300 KB; fonts first load 152.3 of 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Farm map step with search results | viewed, scrollWidth 360, search box, search button, GPS button and results all 48px | mr | `docs/screenshots/phase8/map-search_mr_360.png` |

Not verified: a real search against the live Nominatim server (the screenshot answers it from a stub); a real GPS fix on a phone; map tiles are blocked in the sandbox so the map area is blank in the screenshot; the Leaflet attribution links stay 15px tall (library element, unchanged); hi and desktop widths; Marathi and Hindi wording not reviewed by a native speaker.

## Phase 8: profile-fed scheme matching (2026-12-19)
- ruff: All checks passed. Backend: 329 tests, 328 passed in the container; the 1 failure (`test_error_codes_translated`) is only because the container does not mount `../frontend`; re-run with the frontend mounted: 2 passed. New: `tests/test_scheme_profile_match.py`, 21 passed (each fact flips a scheme result both ways; presence guard proven by `test_presence_guard_fails_when_the_result_is_empty`).
- Frontend: `tsc --noEmit` clean; vitest 329 passed (20 files), including `ProfileMatching.test.tsx`.
- Bundle (gzip): read-only screen 123.2/300 KB, form screen 160.5/300, map 169.1/300, form+map 206.4/300, fonts 152.3/200 KB.
- **360px Marathi screens: NOT YET VIEWED.** They need the rebuilt stack and a signed-in session; to be viewed in Chrome with the demo accounts and saved under `docs/screenshots/phase8/`. Phase gate is open until then.

## Phase 8 addition: "Try a demo account" dropdown on sign-in (2026-12-19)
Shown only when the server answers `GET /auth/demo-accounts/` (404 unless `DEMO_LOGIN_ENABLED`); renders nothing otherwise. Lists the usable demo accounts by role and name, hides roles that have no screens (industrial buyer, scheme admin), and fills the username and the shared demo PIN; the person still presses Sign in. Frontend: `tsc` clean, vitest 331 passed, exit code 0 (checked by exit code, not only by the summary line). A latent test fault was found and fixed on the way: `AdminPin.test.tsx` faked the change-PIN answer as `{}`, which crashed the redirect and printed an unhandled error that a pass-count filter hid; the real endpoint returns the full user. Guard proven by breaking it: with the role filter removed, the "hides roles with no screens" test fails. Bundle gzip: form screen 160.5 of 300 KB, fonts 152.3 of 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Sign in with the demo picker, farmer chosen | viewed, scrollWidth 360, no control under 44px | mr | `docs/screenshots/phase8/login-demo-picker_mr_360.png` |

Not verified: against the live server (the screenshot answers the demo list from a stub); a real phone; hi and desktop widths; Marathi and Hindi wording not reviewed by a native speaker.

## Phase 8 change: one Schemes page with search (2026-12-19)
Frontend: `tsc` clean; vitest 331 passed, exit code 0 (old panel tests replaced by 7 in `features/schemes/SchemesSearch.test.tsx`: flat list sorted by usefulness, search by name and by summary in the language on screen, no-match message and recovery, distinct-question count, hidden when all answered, Marathi with no raw keys). Guard proven by breaking it: with the sort removed the ordering test fails. Home and Profile no longer render a schemes panel (confirmed on a 360px load of Home: no panel). Bundle gzip: form screen 160.5 of 300 KB, fonts 152.3 of 200 KB.

| Screen | 360px | Language | Evidence |
|---|---|---|---|
| Schemes page: search, questions card, flat list | viewed, scrollWidth 360, controls 44px or more after the directory link fix | mr | `docs/screenshots/phase8/schemes-search_mr_360.png` |
| Schemes page with a search typed | viewed | mr | `docs/screenshots/phase8/schemes-search-filtered_mr_360.png` |

Not verified: against the live server (API stubbed in the screenshot); a real phone; hi and desktop widths; Marathi and Hindi wording not reviewed by a native speaker; the scheme detail page's question flow was not re-walked.

## Phase 8 fixes from the farmer walkthrough: D-06 and D-08 (2026-12-20)
- **D-06** (primary action out of thumb reach): the main "add" button on Farms and on Requirements now floats above the bottom tabs on phones (`PageHeader thumbAction`), and stays beside the title on desktop. Measured at 360px Marathi on Farms: button 48px tall, top at 656 and bottom at 704 of a 780px screen, just above the tabs. Evidence: `docs/screenshots/phase8/farms-thumb-action_mr_360.png`. Other pages' create buttons that sit in the top-right are not yet moved.
- **D-08** (PM-KUSUM "a few answers are still missing" with nothing to answer): when a scheme is undecided only because the decision is the State agency's, the label now reads "Decided by the State agency, not by your answers". Schemes with an answerable question keep the old label. Guard proven by breaking it: with the check forced off the new test fails.
- **D-07** (a place name in the farm search box after a reload): not reproduced here. The search box is plain page state and the farm form keeps no draft, so the app writes no place name to local storage. Most likely the browser's own form restore on reload. To settle it: after the reload, list the localStorage keys of localhost:8080 and look for any value holding a place name.
Frontend: `tsc` clean, vitest 334 passed, exit code 0; bundle gzip fonts 152.3 of 200 KB.

### Walkthrough continued after pulling 3f3c966 and rebuilding web (demo_farmer_1, 2026-12-20)
| Role | Screen / flow | Result | Notes |
|---|---|---|---|
| farmer | Farms: "Add a farm" button position (was D-06) | PASS, fixed | floats above bottom tabs at 360px in Marathi (`farms-add-button-thumb-mr_360_walkthrough.jpg`) |
| farmer | Farm Edit (rename, area 3.25) | PASS | `PATCH /farms/{id}/` 200, list shows new values |
| farmer | Farm Delete (confirm sheet) | PASS | `DELETE` 204; list back to 2 demo plots. Confirm sheet body repeats its title and does not name the farm (D-09, Low) |
| farmer | Schemes: PM-KUSUM label (was D-08) | PASS, fixed | "Decided by the State agency, not by your answers" (en); Marathi version fits at 360 (`schemes-page-list-mr_360_walkthrough.jpg`) |
| farmer | Schemes: search "insurance" | PASS | filters to 1 scheme (PMFBY) |
| farmer | Schemes: "Answer questions" sheet, Yes/No answers | PASS (open/close only) | sheet closes with hardware Back and stays on /schemes with the search kept. Answers not changed this round |
| farmer | Schemes page 360px Marathi: top, list | PASS | `schemes-page-top_mr_360_walkthrough.jpg`, `schemes-page-list-mr_360_walkthrough.jpg`. Questions sheet at 360px Marathi not yet viewed |
| farmer | Document upload (generated JPEG, 6 KB, Marathi UI) | PASS | `POST /documents/` 201; listed under "जमीन नोंद (७/१२)" |
| farmer | Document View | UNCLEAR | `GET /documents/{id}/signed-url/` 200 (signed URL flow), but nothing visibly opened (possible popup block); D-10, unconfirmed |
| farmer | Document Remove | NOT DONE | left the test upload in place; needs user OK |
| D-07 | place name in localStorage | CLOSED | after reload, the 7 localStorage keys (language, tokens, two drafts) contain no place name; treated as browser form restore |

Product note from the user (not a defect, not acted on): the Schemes page should not ask for or list documents; farmers upload those on the government portal. Our app should only ask questions, let the farmer pick or type answers, and show schemes from them. To consider in the fix list: the scheme detail "what you need" document list and the two document-status questions ("land papers for the field you want to insure", "land record entered on the scheme portal").

### Farmer listing flow (demo_farmer_1, 2026-12-20)
Note: the user said the schemes flow changed (no documents card, 9 questions instead of 11) in a build that is in the next pull; the Schemes results above are from the build before that.

| Role | Screen / flow | Result | Notes |
|---|---|---|---|
| farmer | Document Remove (inline "Yes, remove / Keep" confirm) | PASS | `DELETE /documents/{id}/` 204, empty state back |
| farmer | New listing: map step, place search, Next, details form | PASS | quantity and price have `inputmode=decimal` |
| farmer | Save listing as draft | PASS | `POST /market/listings/` 201; "10 quintal available of 10" |
| farmer | Listing photo upload (generated PNG) | PASS | `POST .../photos/` 201, thumbnail via `signed-url/` 200, "Sent at 2 KB" |
| farmer | Publish listing | PASS | `POST .../publish/` 200; status Open |
| farmer | Close listing | PASS | `POST .../close/` 200; tomato test listing now Closed |
| farmer | Sign out | PASS | back to /login |

Defects / requirements, not fixed: **D-11** "New listing" is top-right on the listings screen (same thumb-reach issue as D-06; the fix covered Farms and Requirements only), Low. **D-12** a listing can be saved as a draft AND published with 0 photos (`publish` returned 200 with "Photos (0)"); the user's requirement is that photos are compulsory for a crop listing, Medium. **D-13** (requirement from the user) the Grade dropdown (A/B/C) gives no description of what each grade means, Low/Medium. **D-14** the sign-in form keeps the last typed username (`demo_farmer_1`) after sign out, Low (shared-phone privacy).
## Phase 8 change: schemes ask questions only (2026-12-20)
Backend: ruff clean, 328 passed (document-question test replaced by one asserting the two questions are gone and the portal notes exist). Frontend: `tsc` clean, vitest 334 passed, exit code 0; the question-count floor in `locales.test.ts` moved from 10 to 9 to match the 9 remaining questions; build and bundle within budget. Not verified: the changed scheme page on the live stack (needs `seed_schemes` rerun, see DECISIONS); 360px Marathi view of the scheme page after this change; hi and desktop widths; Marathi and Hindi wording of the two new notes not reviewed by a native speaker.

## Phase 8: walkthrough defect fixes (2026-12-20)
Gate run on the final tree (exit codes checked, not only summary lines):

| Gate | Result |
|---|---|
| `ruff check .` | exit 0 |
| backend `pytest` (full, container) | 330 passed, exit 0 (757 s) |
| `tsc -b` | exit 0 |
| `vitest run` (full) | 27 files, 355 passed, exit 0, no unhandled errors |
| `npm run build` | exit 0 |
| `npm run budget` | within budget: read-only 171.5, form 208.8, map 217.4, form+map 254.7 of 300 KB gzip; fonts 152.3 of 200 KB |

Pre-existing, found while checking exit codes: on the baseline `397e082`, `vitest run` printed all-passed but exited 1 (363 unhandled `AbortSignal` rejections from jsdom vs Node fetch in the router tests, plus route fixtures answering order actions with `{}`). Fixed in `813e4ea` (`src/test-setup.ts`, `routes.fixtures.ts`). Earlier "329/329" summaries in this file did not check the exit code.

| Defect | Fixed | Test(s) | Screenshot (360px, from a 360px frame, not a real phone) | Not verified |
|---|---|---|---|---|
| D-11 New listing / New sale lot buttons top-right | yes (Listings, Sale lots; Farms and Requirements were already done; no other page has a top-right create button) | `components/thumbActions.test.ts` (scans every PageHeader; proven by removing `thumbAction` from Lots) | `listings-new-button-thumb-mr_360_fixes.jpg`, `...-en_...` | Sale lots page not viewed on screen (FPO account not signed in) |
| D-12 listing needs a photo | yes: backend `listing_needs_photo` 400, form note, Publish disabled with reason | `test_listing_cannot_be_opened_without_a_photo`, `test_seeded_demo_listings_all_have_a_photo`, `ListingPhotoRequired.test.tsx` (proven by removing `disabled`) | form note: `listing-form-grade-guide-photo-note-mr_360_fixes.jpg` | Draft card with disabled Publish not viewed at 360px (unit test only). Seeded demo listings get a marked "DEMO PHOTO" card (docs/DECISIONS.md) |
| D-13 grade descriptions | yes, as the owner chose: A/B/C kept with a general guide, labelled "not a government grade". No official source for A/B/C exists (docs/GRADE_SOURCES.md); crops covered by official sources: none | `GradeHelp.test.tsx` (proven by removing the note) | `listing-form-grade-guide-photo-note-mr_360_fixes.jpg` | Hindi not viewed on screen; Agmark tables not read in full |
| D-14 sign-in keeps username after sign-out | yes in code: `tokenStore.clear()` (sign-out and 401) removes the login draft | `SignOutForgetsUsername.test.tsx` (2 of 3 fail when broken) | none | Live check inconclusive: after signing out in Chrome the field was refilled, almost certainly by the browser's saved-login autofill. Not logged here, it is the user's own username |
| D-02 "Answered on" raw ISO | yes (`dateOfTimestamp`) | `format.test.ts` (en/mr/hi) | none | Not seen on screen: it only shows after answering, and I did not answer on the demo account |
| D-03 help says "not eligible" | yes ("may not suit", mr/hi/en) | `locales/neverEligible.test.ts` | `schemes-questions-institution-help-mr_360_fixes.jpg` | Hindi not viewed |
| D-09 delete-farm sheet | yes: farm name in the body, title once, wider gap before Cancel | `FarmDeleteSheet.test.tsx` (en/mr/hi, proven by reverting) | `farm-delete-sheet-names-farm-mr_360_fixes.jpg` | none |

Also seen on screen after the rebuild: the Schemes page shows "9 small questions" (new schemes build), prod backend and web rebuilt and `seed_market` re-run so demo listings carry photos.
Skipped by instruction: D-10 (user checks View by hand), D-04, D-05. Walkthrough of the other roles and the 10 integrated flows is still not done.

## Walkthrough pass 2 (2026-12-20) — nothing fixed in this pass
Stack: web and backend rebuilt from `0f5126c`; pull said "Already up to date". 360px views are from a 360px frame, not a phone.

### A. Gaps from the last report
| Step | Result | Defect | Screenshot |
|---|---|---|---|
| A1 D-14: sign out, check sign-in form | Tokens are cleared (no `agroverse.tokens` key). The username field is filled and matches `:-webkit-autofill`, so **Chrome autofill filled it**; the app then writes whatever is in the field into `agroverse.draft.login`, so autofill re-creates the "remembered username". sessionStorage is empty. Our sign-out clearing works; the draft is not independent of the browser. | D-15 | none |
| A2 D-02: answer a question, read "Answered on" | PASS: "20 डिसें, 2026 रोजी उत्तर दिले". Answered: **"Is this land held by an institution…" = No** on demo_farmer_1 (undo by clearing that answer). Card went from 9 to 8 questions left. | | `schemes-answered-on-date-mr_360_walkthrough2.jpg` |
| A3 D-12: draft card at 360px Marathi | PASS: "फोटो (0) · आवश्यक" on the button, a note, Publish greyed out. A test draft **wheat, 4 quintal, ₹2,500** was created on demo_farmer_1 and is still a draft (no delete endpoint; close it to tidy). | | `listing-draft-publish-disabled-mr_360_walkthrough2.jpg` |
| A4 Schemes after the questions-only change | PASS: no "What you need" documents card on PM-KISAN or PMFBY; 9 questions at start. **FAIL against the expectation**: the PM-KISAN land-record note and the PMFBY land-papers note are not in "What we could not check" ("इथे माहीत नाही"); that section lists only the exclusion-list change and deadlines (PM-KISAN) and crop list, deadline, sum insured, insurer (PMFBY). | D-16 | `scheme-pmkisan-not-asked-section-mr_360_walkthrough2.jpg`, `scheme-pmfby-top-mr_360_walkthrough2.jpg` |

New defects:
- **D-15** (Low) Sign-in username comes back after sign-out via Chrome autofill, and the app persists the autofilled value into the login draft. Steps: sign out, look at the sign-in form and localStorage. Expected: empty form on a shared phone. Actual: filled (autofill) and stored.
- **D-16** (Medium) The section titled "this scheme asks something this app doesn't ask you yet" (PM-KISAN, PMFBY) lists "bank account linked to Aadhaar" and "e-KYC done", but the app does ask both in the questions sheet. The land-record / land-papers notes the owner expected under "what we could not check" do not appear anywhere on either page.
- **D-17** (Medium, scheme data) The PMFBY page lists the Aadhaar-linked-bank item with the source line "PM-KISAN: PIB Release ID 2330414". A PM-KISAN source is cited as a reason on a crop-insurance scheme. Needs a source check; nothing in the app should cite a document for a scheme it was not read for.
- **D-18** (Low) On PMFBY the same "doesn't ask you yet" section also holds the premium-cap sentence (2% of sum insured…), which is not a question the app could ask.

### Walkthrough pass 2: buyer half (English only, owner's instruction) and one change
Owner changed scope mid-pass: English only, and only check that everything is translated. Locale audit (script over en/mr/hi): 857 keys each, 0 missing, 0 extra; the only values identical to English are the app name, the "English" label and `equipment.quoteSum` (a pure ₹ formula). Raw-key scan of the visible text (regex for `a.b.c` keys and `{{`) found none on the buyer's listing list, order sheet and order page.

| Step | Result | Defect | Screenshot |
|---|---|---|---|
| B list view (buyer) | PASS: 9 open onion listings; 5 flagged Demo | D-19 | |
| B map view | PASS: 9 pins, each a 44x44 hit box; list toggle present | (D-20 withdrawn) | `buyer-listings-map-mr_360_walkthrough2.jpg` |
| Offer over the available quantity (50 of 10) | Blocked by the form: Send is disabled, no reason shown. The server's refusal was not reached from the screen (covered by backend tests) | D-21 | `buyer-offer-over-quantity-disabled-no-reason-mr_767_walkthrough2.jpg` |
| Partial offer 4 quintal at ₹1,900 on the farmer's ₹2,000 onion | PASS: `POST /market/offers/` 201, appears under Offers as waiting for the seller | | |
| New order 2 quintal at ₹1,780 (Demo Farmer 001) | PASS: `POST /market/orders/` 201, total ₹3,560 correct, status Pending, page has no raw keys | | |
| Requirement form | PARTIAL: opened; the delivery map says "Place the farm on the map." Not saved yet | D-23 | |

New defects: **D-19** (Medium) three open "Smoke Farmer" onion listings (₹1,800, grade A, two partly ordered) carry no Demo badge: leftover test data that looks real. **D-21** (Medium) over-quantity offer disables Send with no explanation. **D-22** (Low) `<html lang>` stays "en" while the UI is in Marathi. **D-23** (Low) buyer delivery map hint says "farm". Unconfirmed: in the 360px frame the language once came back as English after a reload; not reproduced on the main tab. Buyer header has no Profile button (check whether intended).

**Change made at the owner's request (not a defect fix):** listing cards show a place name, never coordinates. Test: `ListingPlaceName.test.tsx` (fails when coordinates are put back), backend `test_listing_stores_and_exposes_its_place_name`, `test_short_name_...`, `test_backfill_...`. Gates: ruff 0, migration drift 0, kisanmandi + boundaries + error-code tests 46 passed, tsc 0, full vitest 28 files / 357 passed exit 0. Seen on screen: all 9 buyer cards show a name, 0 coordinates (`buyer-listing-card-place-name-en_767_walkthrough2.jpg`). Not verified: the farmer form's live reverse lookup (needs a farmer sign-in and a new listing), and Marathi/Hindi on the card.

| Requirement: onion 5 quintal, up to ₹2,000, by 15 Jan 2027, 100 km | PASS: `POST /market/requirements/` 201; "See matches" `GET .../matches/` 200; matches ranked with "Why this match" reasons and Place order / Make an offer buttons. No raw keys | D-24 | `buyer-requirement-matches-en_767_walkthrough2.jpg` |

- **D-24** (Low) The "Why this match" lines show raw numbers ("Asking ₹1800.00, within your limit of ₹2000.00", "90.000 available, you need 5.000") while the rest of the app shows "₹1,800" and "90 quintal".

### Walkthrough pass 2: farmer side of the offer and orders (English)
| Step | Result | Defect | Screenshot |
|---|---|---|---|
| Farmer opens Offers | PASS: shows the buyer's 4 quintal × ₹1,900 offer, "Your turn", Accept / Counter-offer / Decline; no raw keys (farmer session came back in Marathi, switched to English) | | `farmer-offer-accept-counter-decline-en_767_walkthrough2.jpg` |
| Accept offer | PASS: `POST /market/offers/{id}/accept/` 200; opens a new Pending order 4 quintal × ₹1,900 = ₹7,600 | D-25 | |
| Confirm order (offer-born, ₹7,600) | PASS: `POST .../confirm/` 200; status Confirmed; "Mark dispatched" with transporter and vehicle fields appears | | |
| Confirm order (direct, ₹3,560) | PASS: `POST .../confirm/` 200 | | |
| Reject path of an offer | NOT REACHED: only one offer was open and it was accepted | | |

- **D-25** (Low) On the order made from an accepted offer, History says "Order placed · Demo Farmer 001" (the seller), although the buyer made the offer.
- **D-26** (unconfirmed) Once the tab moved to Sale lots by itself after a `find` call; not reproduced.

### Phase 8 change: contact phone and order advance (English/Marathi/Hindi, owner request)
| Step | Result | Evidence |
|---|---|---|
| Farmer profile: contact phone, tel keypad, hint | PASS at 360px Marathi. Typed "+91 60000 00001" (a fake test number), `PATCH /farmers/me/` 200, stored `6000000001`, input 48px, type `tel`, inputmode `tel` | `farmer-profile-contact-phone-hint-mr_360_advance.jpg` |
| Confirm sheet with advance percentage | PASS at 360px Marathi: 20% of ₹4,000 previews "आगाऊ ₹800"; confirm sent `advance_percent: 20`; toast shown | `farmer-confirm-sheet-advance-preview-mr_360_advance.jpg` |
| Farmer's advance card and "Advance received" button | PASS: card shows "आगाऊ ₹800 (₹4,000 चे 20%)" and the button | `farmer-advance-card-received-button-mr_360_advance.jpg` |
| Buyer after confirmation | PASS at 360px Marathi: "₹800 आगाऊ द्या (₹4,000 चे 20%)", waiting note, call button; link is `tel:+916000000001`, 44px tall, no horizontal scroll | `buyer-advance-pay-and-call-mr_360_advance.jpg` |
| Older 0% order, buyer | PASS: no advance card and no tel link | seen on screen |
| Advance received | PASS: `POST .../advance-received/` 200, button gone, history shows "आगाऊ रक्कम मिळाली" | seen on screen |
| Second press, retry key, buyer attempt, zero advance | Not pressed on screen (button disappears); covered by backend tests: 409 `advance_already_received`, replay, 403, 400 `advance_none` | `test_advance_and_phone.py` |
| Buyer view while the order was still pending | Not viewed on screen. Covered by backend test (null before confirm) and frontend test | tests |
| Confirm sheet with no phone saved, on screen | Not viewed on screen (phone was saved first). Covered by tests in en, mr and hi | `AdvanceAndPhone.test.tsx` |
| Hindi at 360px, English at 360px | Not viewed; the hint and error text are tested in all three languages | tests |

Presence-before-absence guards, each proved by breaking the code: phone visible to buyer before confirm (2 tests fail), advance cap and zero/farmer-only/already-marked refusals (5 tests fail), advance card always shown, hint removed, 100% cap, amount sent by the client (10 tests fail).

Defects found while doing this (not fixed): **D-27** (Low) after sign-in the interface language switches to the account's saved language, so a language chosen on the sign-in screen is lost; **D-28** (Low) on the order page the primary Confirm button sits mid-page, not in the thumb zone. A mixed-digit Marathi hint (० with 50) was found and fixed in this change.

### Dispatch needs transport details (owner report: "Mark dispatched" accepted empty fields)
Fixed: the server refuses a dispatch with a blank or whitespace-only transporter or vehicle number (400 `dispatch_details_required`, translated en/mr/hi) and the order stays confirmed; the button stays disabled until both fields have text. Tests: 7 backend (`test_advance_and_phone.py`, 5 of them fail when the check is removed) and 2 frontend (fails when the disabled state is removed). Not viewed on screen after the fix.

### Gates for the contact phone, advance and dispatch changes (exit codes checked)
ruff 0, format check 0, migration drift 0; backend full suite 371 passed exit 0 in 11m46s (taken before the dispatch change) plus `test_advance_and_phone.py` + `test_kisanmandi.py` 71 passed after it; `tsc -b` 0; full vitest 30 files, 378 passed, exit 0; build 0; bundle budget within limits (form and map 255.8 / 300 KB, fonts 152.3 / 200 KB). The four repo-walking tests take about 110 s each through the Windows Docker mount, which is why the full suite takes about 12 minutes.

## Phase 8: advance ledger, sign-in language, thumb-zone actions (2026-12-20)

Gates on the final tree: ruff 0, `ruff format --check` 0, migration drift 0, `tsc -b` 0, vitest 393 passed (32 files), build 0, budget within (form+map 256.3/300 KB, fonts 152.3/200 KB). Backend full suite: 388 passed, exit 0 (first run had 1 failure, fixed below).

| Item | Test | Guard proven by breaking |
|---|---|---|
| Mark creates exactly one ledger entry; retry creates no second | `backend/tests/test_advance_ledger.py` | removing the ledger write failed 9 tests |
| Remaining = total - advance - other payments; over-payment refused; unmarked advance does not reduce remaining | same file | removing the exists and room checks failed 3 tests |
| Sheet note and "Remaining" in mr/hi | `OrderActionsAndLedger.test.tsx` | removing the note failed it |
| D-27 | `frontend/src/lib/signInLanguage.test.tsx` | disabling the branch failed it |
| D-28 role by status matrix | `OrderActionsAndLedger.test.tsx` | static bar and cancel-inside-bar both failed it |

Data fix for existing orders: `backfill_advance_payments` (run on the prod stack: added 1, then added 0).

Screenshots, 360px (`docs/screenshots/phase8/`, suffix `_ledger`):
- Phone hidden before confirmation: `buyer-pending-order-no-phone-no-advance-cancel-far-mr_360_ledger.jpg`; never on listings: `buyer-listing-card-place-name-no-phone-mr_360_ledger.jpg`.
- No-phone hint on the confirm sheet, Demo Farmer 010 (no phone): `farmer-confirm-sheet-no-phone-hint-{mr,hi,en}_360_ledger.jpg`; thumb bar: `farmer-pending-order-thumb-bar-confirm-mr_360_ledger.jpg`.
- Dispatch disabled: `order-dispatch-disabled-spaces-only-mr_360_ledger.jpg`, `order-dispatch-disabled-vehicle-filled-transporter-blank-mr_360_ledger.jpg`, `order-thumb-bar-dispatch-disabled-opaque-mr_360_ledger.jpg`.
- Advance card and ledger entry with "Remaining": `order-advance-card-and-ledger-{mr,hi,en}_360_ledger.jpg`, `order-ledger-advance-entry-remaining-{hi,en}_360_ledger.jpg`.
- Profile phone field: `farmer-profile-contact-phone-{hi,en}_360_ledger.jpg`; farmer Mark delivered bar: `order-thumb-bar-mark-delivered-farmer-mr_360_ledger.jpg`.
- D-27 seen live: tapped Marathi on sign-in, stayed Marathi after sign-in (no screenshot).

NOT verified on screen: "Advance not yet confirmed by the farmer" note in the real app (unit test only); buyer's Record-a-payment sheet showing "Remaining" (unit test only); over-payment refusal in the UI; D-27 where the saved language differs (I did not check the buyer's saved language); bar for every role at 360px Marathi (only farmer pending/dispatched, buyer pending seen); confirm sheet with a phone present in hi/en. Test photo for the Demo Farmer 010 listing is an app screenshot.

Backend full-suite note: the first full run failed `test_money.py::test_the_database_itself_refuses_an_overpayment...` because its raw SQL insert omitted the new `is_advance` column, which had only a Django-side default. Fixed with a database default (core migration 0015, `db_default=False`), so a raw insert still works. Second full run: 388 passed, exit 0. Rebuild applies 0015 on container start.

## Phase 8: in-app notifications and smoke clean-up (2026-12-20)

Gates: ruff 0, `ruff format --check` 0, drift 0, `tsc -b` 0, vitest 428 passed (33 files), build 0, budget within (form+map 206.8/300 KB, fonts 152.3/200 KB). Backend full suite: 413 passed, exit 0 (scripts and frontend mounted so the smoke-script and kinds tests run).

| Item | Test | Guard proven by breaking |
|---|---|---|
| Each event tells exactly the right user, none other | `backend/tests/test_notifications.py` (22 tests) | handler creating nothing failed 14 |
| Retried event, redrained event, replayed HTTP action: no duplicate | same | stripping `source_event` failed 1 |
| Another user's notification is a 404, read-all never reaches it | same | removing the recipient filter failed 2 |
| No phone, PIN or reason in params; forbidden keys refused | same | skipping the param check failed 6 |
| Event rolls back with the action | same | |
| Retention deletes read >90 days only, safe twice | same | |
| Smoke listings closed + demo, real ones untouched, twice safe, script cleans up | `backend/tests/test_smoke_cleanup.py` | script `finally` removed failed 1; command close removed failed 2 |
| Every backend kind reads in mr/hi/en with no key, no empty slot, no fall-back sentence; plurals; links | `frontend/src/features/notifications/Notifications.test.tsx` (17) | deleting a Hindi key failed 1 |
| Bell badge, 9+ cap, polling stops when hidden and resumes, only the count is polled | same | polling in background failed 1; polling the list failed 2; no cap failed 1 |
| Unread count drops after read and read-all; thumb-zone Mark all read; empty state in 3 languages | same | |

Production check (real stack, 360px, Marathi): farmer 010 confirmed an order, which created exactly one `order.confirmed` row for the buyer and none for the farmer; the buyer's offer created exactly one `offer.received` row for the farmer. Smoke clean-up on prod: `closed 3, already closed 0, marked demo 3, skipped 0`, then `closed 0, already closed 3, marked demo 0, skipped 0`.

Screenshots (`docs/screenshots/phase8/`, suffix `_notifications`): `notifications-empty-state-{mr,hi}_360`, `bell-with-badge-buyer-home-mr_360`, `notifications-list-order-confirmed-buyer-mr_360`, `notification-opened-its-order-buyer-mr_360`, `bell-with-badge-farmer-home-mr_360`, `notifications-list-offer-received-farmer-mr_360`, `notification-opened-its-offer-farmer-mr_360`.

NOT verified on screen: the notification kinds other than order.confirmed and offer.received (covered by tests only, with the sentences checked in all three languages in a unit test, not seen in the app); the English empty state and the Hindi list; the "9+" badge in the real app; the 30 s poll in a real browser tab (tested with fake timers); a booking, document-read or FPO invitation notice arriving; paging past 50 notices; the 90-day deletion on the running beat container (the task is registered and the command is tested, but 90 days of real data does not exist). The listing photo used for Demo Farmer 010 is an app screenshot. The header change (44px buttons, logo hidden under 420px) was viewed in Hindi, Marathi and English on the notifications page only, not on every screen.

## Phase 8 walkthrough pass (defect log, nothing fixed in this pass)

| ID | Where | Steps | Expected | Actual | Screenshot |
|---|---|---|---|---|---|
| D-29 | FPO page, Marathi, 360px | Sign in as demo_fpo_1, open My FPO, type `demo_farmer_61` (already a member), press invite | Error in Marathi | Red banner reads "This farmer is already invited." in English | `fpo-invite-already-invited-english-error-mr_360_walkthrough.jpg` |
| D-30 | Add machine, step 3 (map), Marathi, 360px | Open My resources, Add machine, go to step 3 | Every link 44px | The "Leaflet" and "OpenStreetMap" attribution links are 14px tall | `machine-add-step3-location-map-mr_360_walkthrough.jpg` |
| D-31 | Availability sheet, Marathi, 360px | Add a window 22 Dec 08:00 to 31 Dec 20:00 | Remove link is one line, 44px | The "काढा" link breaks into two lines ("का / ढा") in a narrow box | `machine-availability-window-added-mr_360_walkthrough.jpg` |
| D-32 | Availability sheet, Marathi | Look at the From and To fields | Date fields in the chosen language | Native date fields show "mm/dd/yyyy --:-- --" (English), and times show "AM/PM" in the Marathi list | same file |
| D-33 | Machine and labour cards, Marathi, 360px (owner request) | Open My resources (machine card), and Find results | Each card shows where the owner or resource is (village, taluka, district), as listing cards already do | My resources card shows only type and rate. In Find, the pin line under the machine reads "Demo Machinery Provider 1" (the provider name), not a place, so nobody can tell where it is. Booking cards show no place either. The labour crew card ("Walkthrough harvest crew") also has no place (`labour-crew-added-no-location-mr_360_walkthrough.jpg`) | `machine-added-mr_360_walkthrough.jpg`, `farmer-find-machine-card-location-line-shows-provider-name-mr_360_walkthrough.jpg` |
| D-34 | Booking confirm sheet, Marathi | Request 23 Dec 09:00 to 13:00 | Duration shown once | Shows "4 तास (4 तास)", the same figure twice | `farmer-booking-confirm-sheet-mr_360_walkthrough.jpg` |
| D-35 | Farmer consent page, Marathi | Press "संमती मागे घ्या" | A confirm step or an undo, since the FPO loses access at once | Consent is withdrawn on a single tap, with no confirmation (it can be granted again) | `farmer-consent-withdrawn-mr_360_walkthrough.jpg` |

Passed so far: lot from two farmers (service refused a second open lot, `listing_in_open_lot`); machine added with a map tap; availability window saved; booking request sent; consent withdrawn then granted again, each creating exactly one notice for demo_fpo_1 (`fpo.consent_revoked`, `fpo.consent_granted`, params only the actor name); the booking request created one `booking.requested` for demo_machine_1 and none for anyone else. Notices were checked in the database; the FPO and machinery bells are viewed after sign-in below.
| D-36 | Machinery provider's bell, Marathi | Farmer requests a booking; provider taps the "wants to book" notice | Opens the "for my machines" tab with that request | Opens Bookings on the "my requests" tab, which says "No bookings yet"; the request is one tab away | `machine-notice-opens-wrong-tab-empty-mr_360_walkthrough.jpg` |
| D-37 | Farmer booking card, Marathi | On a confirmed booking press "बुकिंग रद्द करा" | A confirm step before cancelling a confirmed booking | Cancelled at once on one tap, right under the payment button, no confirmation (same class as D-35) | `farmer-booking-cancelled-mr_360_walkthrough.jpg` |

Machinery result: clash on 23 Dec 11:00 to 15:00 against the confirmed 09:00 to 13:00 booking was refused with HTTP 409 (server log), and the sheet showed a readable Marathi sentence naming the clashing window (`farmer-clashing-booking-refused-409-message-mr_360_walkthrough.jpg`); no second row was created. Notices seen on screen: provider's bell (booking requested), farmer's list (booking confirmed). Cancel notice for the provider checked below.

Labour result: provider added a crew (type fixed to "harvest labour crew", crew size numeric), set 22 to 30 Dec availability; farmer requested 3 workers on 24 Dec (3 x ₹3,000 x 1 day = ₹9,000, with "8 hours rounded up to 1 day" shown); the provider's bell showed 1 with the right Marathi sentence; the provider accepted; each step made one notice for the other side only (`booking.requested` for demo_labour_1, then `booking.confirmed` for demo_farmer_10, the latter checked in the database). Screenshots: `labour-bell-booking-requested-mr_360_walkthrough.jpg`, `labour-booking-accepted-mr_360_walkthrough.jpg`.
| D-38 (D-10 outcome) | Documents page, Marathi, 360px | As demo_farmer_10 upload a small test image (green rectangle, labelled DEMO), press "पहा" (View) | The document shows on screen | Server log: `signed-url` 200, then `download/?token=...` 200. The code serves it with `as_attachment=True`, so it is a download, not a view; a blank tab opened and closed at once and I saw nothing on screen. The sign-in-protected signed URL itself works | `farmer-document-uploaded-view-button-mr_360_walkthrough.jpg` |
| D-39 | Documents page copy, Marathi | Read the intro line | Honest about who can read | It says only the farmer can open the documents and nobody else sees them; a platform admin can read them (audited, with a reason). Wording should say so | `farmer-documents-page-mr_360_walkthrough.jpg` |

| D-40 | `npm run budget` | Build, run the budget | The same figure every time | `by('index-')` takes the first file starting with "index-", which can be the CSS instead of the JS, so the read-only screen figure swings between 123.9 KB and 176.0 KB with the hash. Real figure at HEAD is 176.0 KB; now 177.0 KB. Under budget either way | n/a |
| D-41 | Admin PIN reset, reload or deep link | Open `/admin/pin-reset` directly or press reload on it | The PIN reset screen | nginx sent it to Django's admin (302 to the admin login, then a blank frame with X-Frame-Options DENY). Fixed in this pass at the owner's request, with a test (`src/lib/nginxRoutes.test.ts`) | n/a |
| D-42 | Platform admin screens | Sign in as the demo admin (or the real admin) | A screen to read a farmer document with a reason code, to see the audit log, and a user list | None of the three exists. The admin menu is Home, Market, Farms and PIN reset only. The document read with a reason works on the API only (`test_admin_read_requires_reason_and_writes_audit_row`, `test_a_demo_admin_cannot_open_a_real_farmers_document`); the audit log has no screen at all | n/a |

### Demo admin audit (every admin capability, real admin vs `demo_admin_1`)

| Capability | Real admin | demo_admin_1 | Test |
|---|---|---|---|
| PIN reset (`/auth/reset-pin/`, screen at 360px Marathi) | yes | yes on demo people; 404 on a real person | `test_the_demo_admin_can_act_on_demo_records`, `..._refused_every_action_on_a_real_person` |
| Document read with reason code and audit row | yes (API only) | yes on demo documents; 403 on a real one, nothing audited, nobody told | same two |
| Document list / detail | all | demo only; real is 404 | `test_the_demo_admin_never_sees_a_record_with_a_real_person_on_it` |
| Farmers, farms (read, edit, add), FPOs, memberships | all | demo only; adding a farm for a real farmer is 403 | same |
| Listings, offers, requirements, orders, payments, sale lots | all | demo only; an order with any real party is 404; cancelling a demo order works | `test_a_record_that_mixes_demo_and_real_people_is_hidden_from_the_demo_admin` |
| Equipment / resources (view) | all active | demo owners only | `test_every_admin_screen_gives_the_demo_admin_what_the_real_admin_gets` |
| Bookings | not allowed for either (admin is not a requester or provider) | same | n/a |
| Audit log view, user listing, scheme admin, Django admin site | none exists for either | same | n/a (D-42) |
Parity: on demo data both admins get the same status and the same rows on all ten admin lists. Nothing was blocked for the demo admin for any reason other than "target is not demo data", so no new action had to be opened. Guards proved by breaking: confinement switched off failed 3, admin list returning nothing failed 4, the 403 and 404 checks removed failed 2 (earlier run).

### Sign-in label, stale chunk and service worker
- Label: the locale files had the suffix from the previous commit (en "Try a demo account (Just for evaluation)", hi, and now mr "(फक्त मूल्यमापनासाठी)", with the owner's wording). The service worker was not the cause: it caches fonts only and never app code. The web container had not been rebuilt when the owner looked (the edit was made before the rebuild finished), and an already open tab keeps its old bundle until reloaded. The container now serves a bundle that contains all three strings. Test: `PinLogin.test.tsx` "Demo picker label says it is for evaluation" (3 tests, exact text, guard proven by removing the Marathi suffix: 1 failed).
- Stale chunk: `src/components/RouteError.test.tsx` (8) and `src/lib/serviceWorker.test.ts` (3); guards proven by breaking (no flag stored failed 1, raw error shown failed 4, no reload failed 1, worker keeps caches failed 1, page served from cache failed 1). Seen live at 360px in Marathi: the chunk was blocked on purpose, the page reloaded once by itself, the second failure showed the friendly screen, and Reload recovered when the chunk came back. Screenshot `stale-chunk-friendly-screen-mr_360_walkthrough.jpg`; English empty state `notifications-empty-state-en_360_notifications.jpg`.

### Language control is a dropdown (owner request)
`LanguageSwitcher` is now one native `<select>` (mr, hi, en, each in its own script): 44px high, 85px wide, so the top bar fits at 360px in all three languages with room to spare (checked on the demo admin's home: `headerFits` true, no sideways scroll, language switches the page). Tests: `src/components/LanguageSwitcher.test.tsx` (2; guards proven: a missing language failed 2, a dead onChange failed 3 including the two sign-in-language tests that now use the dropdown). Screenshot `language-dropdown-header-en_360_walkthrough.jpg`. Not verified: the phone's own full-screen picker (a native control a script cannot open), and the dropdown on the sign-in screen by eye.

### Gates after the demo admin, stale chunk, dropdown and label changes (2026-12-20)
ruff 0, `ruff format --check` 0, migration drift 0, backend full suite 421 passed exit 0 (scripts and frontend mounted), `tsc -b` 0, vitest 445 passed in 37 files, build 0, budget 0 (read-only screen 176.9 KB, form and map 259.8 KB of 300 KB; fonts 152.3 of 200 KB; see D-40 for why the earlier 123.9 KB figure was wrong).

### Walkthrough pass: farmer evidence (demo_farmer_10, 360px)
| Step | Result | Defect | Screenshot |
|---|---|---|---|
| "9+" badge: 63 unread notices made with the app's own notify function (not real actions), badge reads 9+, 24px badge inside a 48px bell, header fits | pass | – | bell-badge-nine-plus-farmer-home-mr_360_walkthrough.jpg |
| Notices page 1 shows 50 cards, pager "पान 1", Previous 48px | pass | – | notifications-page-1-fifty-cards-mr_360_walkthrough.jpg |
| Page 2 shows the remaining 15, Next disabled | pass | – | notifications-page-2-pager-mr_360_walkthrough.jpg |
| Mark all read: badge disappears, no unread dots left | pass (by script, no screenshot of the result) | – | – |
| Flow 6 schemes: 9 answers saved, scheme list re-sorted (SMAM first, "Answer 9" became "Answer 2") | pass | – | schemes-questions-answered-resorted-en_360_walkthrough.jpg |
| Flow 6 PM-KISAN and PMFBY detail: heading is "Not known here" (the prompt's "What we could not check"); no documents card | partly: no land-paper note about the 7/12 extract or land records appears on either page | D-43 | scheme-pmfby-not-known-here-en_360_walkthrough.jpg |
| Flow 5 residue: empty state, then Harvest complete (3 + 2 quintal from two farms) makes a batch with its trace; "Declare quantity" button present | pass up to the batch screen; declaring the quantity and any sale were not run | – | residue-empty-before-harvest-mr_360_walkthrough.jpg, harvest-complete-sheet-mr_360_walkthrough.jpg, residue-batch-from-two-farms-mr_360_walkthrough.jpg |
| Scheme question dialog: radio inputs are 20px wide (the row around them is 48px, the whole row is the target) | noted, not a defect on its own | – | – |
| Home, listings, equipment, schemes in mr/hi/en: no sideways scroll, no raw keys, header fits | pass | – | – |
Notes: PM-KISAN detail page contains a string that looks like a token to the tool, shown as BLOCKED; nothing was copied. The 62 bulk test notices were deleted afterwards.
D-43 (new): the PM-KISAN and PMFBY pages do not tell the farmer that nobody has checked the land papers (7/12, 8A).

### Walkthrough pass: buyer evidence (demo_agri_buyer_1, 360px)
| Step | Result | Defect | Screenshot |
|---|---|---|---|
| Flow 3: offer of 6 quintal on a listing with 4 left | UI: quantity "+" and Send offer are disabled, nothing says why. Server (service call): refused `offer_exceeds_available` (409), no offer row added | D-44 | buyer-offer-above-remaining-send-disabled-no-reason-en_360_walkthrough.jpg |
| Flow 1: buyer home, listings, orders, order tracking (pending, confirmed, dispatched, advance 20%, history) | pass up to dispatched; marking delivered belongs to the farmer (unchanged by decision) and was not run in this pass | – | buyer-order-tracking-dispatched-mr_360_walkthrough.jpg |
| Buyer home, listings, orders in en/mr: no sideways scroll, no targets under 44px, header with bell fits | pass | – | – |
| Order timeline times in Marathi read "10:04 AM" (English AM/PM) | defect | D-45 | buyer-order-tracking-dispatched-mr_360_walkthrough.jpg |
D-44: the disabled Send offer button gives no reason when the quantity is above what is left.
D-45: times use English AM/PM in Marathi and Hindi (same family as D-32).

### Walkthrough pass: document link, lockout (flows 9 and 10)
| Step | Result | Defect | Screenshot |
|---|---|---|---|
| Flow 9: View on a document gives a signed link; opened with no sign-in at all: 200 for its 120 s; the same link after sign-out: 200 while fresh; after 120 s: 403; tampered token: 403; link without a token: 403 | pass as designed (the token is the credential, it does not depend on the session, so a copied link works for 2 minutes even after sign-out) | – | – |
| Flow 10: five wrong PINs typed by the owner on `demo_fpo_1` (the username was left filled from the picker; the planned spare account `demo_farmer_90` was untouched). Server log: 401, 401, 401, 401, then 429 on the fifth. Screen says "try again in 15 minutes, or have the PIN reset" in Marathi. Lock set for exactly 15 minutes | pass | – | signin-locked-after-five-wrong-pins-mr_360_walkthrough.jpg |
| Correct demo PIN while locked | refused, 429 (server log), still on sign-in screen | – | – |
| Lock cleared on `demo_fpo_1` through the database afterwards | done | – | – |
| PIN box takes letters (inputmode, pattern and maxLength are hints only; only the submit check of exactly six digits rejects them) | defect | D-46 | – |

### Walkthrough pass: flow 8 (offline form), and final table
Flow 8 on the new crop plan form (frame at 360px, Marathi; the network was simulated by making the page's fetch fail, not by switching the phone offline):
- Failure before the request leaves: sheet stays open, data kept, message "काहीतरी चुकले. कृपया पुन्हा प्रयत्न करा.", draft survives a page reload (name and date restored). Pass.
- Server saved it but the reply was lost, then Send again without reloading: same idempotency key, 201, one plan. Pass.
- Server saved it, reply lost, page reloaded, draft restored, Send again: two plans. The key is created fresh when the page loads, so the server cannot recognise the retry. Defect D-47. Test plans left behind: "Walkthrough offline plan", "Walkthrough lost reply" (x2), "Walkthrough draft kept" is only a draft.

| # | Flow / step | Result | Defect | Screenshot |
|---|---|---|---|---|
| 1 | Farmer to buyer to order, tracking, notices (buyer side seen up to dispatched; farmer marks delivered, unchanged) | partly: delivery and its notices not run in this pass | D-45 | buyer-order-tracking-dispatched-mr_360_walkthrough.jpg |
| 2 | FPO lot from two farmers, second open lot for a listing refused (409 by service call, UI hides it) | pass | – | fpo-lot-two-farmers-mr_360_walkthrough.jpg |
| 3 | Offer above remaining quantity | server refuses, UI disables Send with no reason | D-44 | buyer-offer-above-remaining-send-disabled-no-reason-en_360_walkthrough.jpg |
| 4 | Machinery double booking | refused 409, readable Marathi message | – | farmer-clashing-booking-refused-409-message-mr_360_walkthrough.jpg |
| 5 | Residue: harvest complete to batch with trace | pass to the batch screen; declare quantity and sale not run | – | residue-batch-from-two-farms-mr_360_walkthrough.jpg |
| 6 | Schemes: questions re-sort the list; "Not known here" on PM-KISAN and PMFBY; no documents card | partly: no land-paper note | D-43 | schemes-questions-answered-resorted-en_360_walkthrough.jpg |
| 7 | Language on three screens, no raw keys, sign-in language | pass (home, listings, equipment, schemes, sign-in, orders) | – | signin-demo-label-and-language-dropdown-mr_360_walkthrough.jpg |
| 8 | Offline submit | partly, see above | D-47 | – |
| 9 | Document link after sign-out | pass as designed (120 s) | D-38, D-39 | farmer-document-uploaded-view-button-mr_360_walkthrough.jpg |
| 10 | Lockout after 5 wrong PINs | pass; correct PIN refused while locked | D-46 | signin-locked-after-five-wrong-pins-mr_360_walkthrough.jpg |
| P2 | "9+" badge, paging past 50, English empty state | pass | – | bell-badge-nine-plus-farmer-home-mr_360_walkthrough.jpg, notifications-page-2-pager-mr_360_walkthrough.jpg |
| P1E | industrial_buyer and scheme_admin skipped: the demo picker hides them because they have no screens | skipped | – | – |

Fix list the owner asked to carry: D-33 (addresses on machine and labour cards), D-40 (budget script reads CSS instead of JS), D-42 (no admin screens for document reading with a reason code, or for the audit log), plus the new D-43 to D-47.

Could not be verified, and why:
- Real offline mode on a phone, camera capture and the phone's own date and file pickers (a desktop browser and scripts cannot do them).
- Farmer marking delivered and the buyer's delivery notice in this pass (not run, to leave order tracking alone).
- Document-read notice to the farmer and the AuditLog row, on screen: no admin screen exists (D-42); covered by backend tests only.
- FPO invitation notice: every demo farmer is already a member.
- Residue quantity declaration and sale, labour provider and machinery provider screens in Hindi, hi top bar on FPO, labour and machinery homes.
- Demo accounts for industrial_buyer and scheme_admin.
Leftover test data: demo_farmer_10's onion listing, orders, residue batch, test document and test plans; "Walkthrough onion lot"; "Walkthrough tractor" and "Walkthrough harvest crew"; demo_farmer_70's temporary PIN; demo_farmer_1's fake phone. Nothing was deleted without asking.

### Final gates for the walkthrough pass (2026-12-20)
ruff 0, `ruff format --check` 0, migration drift 0 (run earlier in the same tree, backend code unchanged since), backend full suite 421 passed exit 0 (a first run hung at about 85% with no database activity and was stopped; the rerun passed in 26 min), `tsc -b` 0, vitest 445 passed in 37 files, build 0, budget 0 (read-only screen 176.9 KB, form and map 259.8 KB of 300 KB, fonts 152.3 of 200 KB).

### Phase 8 information-only scheme catalogue checks (2026-12-25)
- Backend `tests/test_catalogue.py`: 11 passed; changed backend catalogue files: `ruff check` passed; `makemigrations --check --dry-run`: no changes detected.
- Frontend `Catalogue.test.tsx`: 6 passed; `npm run build` (TypeScript + Vite): passed.
- `npm run budget`: read-only 123.9 KB, form 161.2 KB, map 169.5 KB, form + map 206.8 KB (300 KB limit); fonts 152.3 KB (200 KB limit).
- The two saved catalogue captures are JPEGs, not formal PNG walkthrough evidence. No 360px browser view was performed in this validation run; the phase screen gate is not claimed as passed.
