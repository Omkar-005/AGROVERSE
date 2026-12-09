# Test status

Every test, where it ran, and the result. Nothing is listed as passing unless it was run.

## The three environments

| Label | What it is | What it proves |
|---|---|---|
| **real** | Docker: `postgis/postgis:16-3.4`, Python 3.12, `make test` | everything. **Not run yet** (no Docker on the dev machine). |
| **shim** | Windows, Python 3.13, **real PostgreSQL 16.10**, but geography columns stored as hex-EWKB text and `postgis`/`btree_gist` skipped (this machine's Application Control blocks every extension DLL, including `btree_gist.dll`). | real PG constraints, row locks, transactions, ORM, views, permissions, consent, outbox. **Not** spatial SQL (`ST_DWithin`, `ST_Distance`, GIST), **not** the extension-creation migration ops, **not** the EXCLUDE constraint. |
| **local** | same machine, no database | pure logic |

The shim lives outside the repo (scratchpad) and is not part of the project.

## Backend, shim run (138 passed, 1 failed, 1 skipped)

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
- Backend (Postgres shim, no PostGIS): 139 passed, 1 expected failure, 1 skipped.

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
| Sale lots with items; lot sold-through to an order | NOT viewed (needs a farmer who granted FPO management consent) | | | |
| Match results | UNRUN (needs PostGIS) | | | |
| Keyboard / focus pass (real key presses, desktop width, mr) | done for: sheet focus trap, Escape + focus return, skip link, focus ring on nav/buttons. NOT done: tab order on every screen, native date/select pickers | | | |

Found + fixed in walk-through (a): registering in Marathi reverted the UI to English after sign-up (server stored 'en'); now the chosen language is saved to the profile on register. No horizontal overflow at 360px (scrollWidth == clientWidth) on Listings.

Also fixed: `<html lang>` stayed `en` in mr/hi; now follows the UI language (src/lib/i18n.ts).

Found + fixed on the Offers screen: (1) the counter Sheet rendered inside its animated Card (fixed positioning trapped by the ancestor); Sheet now portals to <body>. (2) Sheet focus went to the Close button; now the first field. (3) `unitName` tolerates a missing unit. A stale Django process (started before the serializer change) was what made the unit show as `units.undefined`; after restart the API returns it.

Touch-target sweep (360px, farmer order page): only the toast close button was under 44px (26px); now 44px. Not yet swept on every screen (see keyboard/focus pass).
Observation, not changed: after declaring the full amount the buyer's "Record payment" button stays available; the server decides whether a second declaration is allowed.

Keyboard pass findings, fixed: (1) Tab escaped an open Sheet into the page behind (aria-modal but no trap) -> Sheet now traps Tab/Shift+Tab; verified 8 Tab presses stay inside, Escape closes and returns focus to the opener. (2) No skip link -> added `nav.skip` (mr/hi/en) + `#main`; verified Enter moves focus to main. Focus ring (3px sky outline) verified visible on nav and buttons.
Vitest: 33 passed after these changes; `vite build` OK.
