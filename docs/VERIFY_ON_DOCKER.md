# Verify on Docker (30 minutes, in this order)

Why this exists: the Windows machine this was built on has no Docker and an Application Control policy
that blocks native DLLs, so PostGIS, `btree_gist` and the native Rollup/esbuild addons never loaded. Backend
tests there ran on real PostgreSQL 16 through a shim (geography stored as text, extensions skipped). Everything
below is what that shim could not prove. **Until each box is ticked, the matching gate is "passed on shim, not on
real PostGIS".** Record each result in `docs/TEST_STATUS.md` (date, commit SHA, pass/fail, output tail).

Needs: Docker with Compose v2, git, a browser. Start from a clean checkout of `main`.

## 0. Stack up
```
git clone https://github.com/Omkar-005/AGROVERSE.git && cd AGROVERSE
make up                                   # postgis, valkey, backend, worker, frontend
docker compose exec backend python manage.py migrate
```
Expect: migrations apply with no error. If `CREATE EXTENSION` fails, stop: that is the first finding.

## 1. Whole suite on real PostGIS (also runs `ruff check .`)
```
make test
```
Expect: `All checks passed!`, then zero failures and **zero skips**. Previously on the shim: 1 expected failure
(extensions test) and 3 skips (PostGIS matching, EXCLUDE row, geographic search). Any remaining skip is a finding.

## 2. The extensions test
```
docker compose run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test backend \
  pytest -q tests/test_roles_seed.py::test_postgis_and_btree_gist_created_by_migration
```
Expect: 1 passed.

## 3. Phase 3 gate (invariant 2, in the database)
```
docker compose run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test backend \
  pytest -q -rs tests/test_khetisadhan.py
```
Expect: all pass, no skips. The two that matter:
`test_database_refuses_two_confirmed_bookings_over_one_interval` (raw ORM insert is refused with
`IntegrityError` by `booking_no_overlap_when_confirmed`) and `test_api_returns_409_naming_the_conflicting_window`.
Also confirm the constraint exists:
```
docker compose exec db psql -U agroverse -d agroverse -c "\d khetisadhan_booking" | grep -i exclude
```
Expect a line `"booking_no_overlap_when_confirmed" EXCLUDE USING gist (resource_id WITH =, tstzrange(...) WITH &&) WHERE ...`.
(Use the DB user/name from `docker-compose.yml` if they differ.)

## 4. PostGIS matching test (Phase 2)
```
docker compose run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test backend \
  pytest -q -rs tests/test_kisanmandi.py -k "matches_are_ranked"
```
Expect: 1 passed (was skipped on the shim).

## 5. Geographic search test (Phase 3)
```
docker compose run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test backend \
  pytest -q -rs tests/test_khetisadhan.py -k geographic
```
Expect: 1 passed (nearest first, 50 km radius excludes Delhi, `distance_km` set).

## 6. Match-results manual test (Phase 2 screen, never run)
`make seed`, then follow the exact steps in `docs/TEST_STATUS.md` under "Match results (manual test)". Record
pass/fail there.

## 7. Equipment demo path in the browser (Phase 3)
`make seed` also runs `seed_equipment`. Sign in (OTP prints in `docker compose logs backend`) as a demo farmer
(`9000000000`), open Equipment, tap **Near me**, request a tractor booking at 360px in Marathi; sign in as the
provider (`9400000000`), open Equipment > Bookings > For my resources, approve; then request an overlapping window
as the farmer and approve it as the provider: expect the 409 message naming the first window.

## 7b. Phase 4 gate (harvest date change flags bookings)
```
docker compose run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test backend   pytest -q -rs tests/test_fasalmitra.py
```
Expect: 4 passed. Browser: as the demo farmer open Equipment > Crop plans, create a plan, attach a confirmed booking, change the harvest date; as the provider the booking shows Reconfirm. Distance-ordered machinery suggestions (nearest first) only appear with real PostGIS.

## 8. Native frontend build without the WASM overrides
```
cd frontend
cp package.json /tmp/package.json.bak
node -e "const p=require('./package.json');delete p.overrides;require('fs').writeFileSync('package.json',JSON.stringify(p,null,2)+'\n')"
rm -rf node_modules package-lock.json && npm install && npm run build && npm test
cp /tmp/package.json.bak package.json && git checkout package-lock.json
```
Expect: install, build and 40 tests pass with native Rollup/esbuild. If so, record it and delete the `overrides`
block and its DECISIONS.md entry in a follow-up commit; if not, the overrides stay.

## 9. Each earlier phase gate under compose
Phase 1 (foundation) and Phase 2 (kisanmandi) gate tests are inside step 1's full run; additionally confirm
`tests/test_boundaries.py` and the concurrency tests passed unskipped:
```
docker compose run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test backend \
  pytest -q -rs tests/test_boundaries.py tests/test_kisanmandi.py tests/test_khetisadhan.py -k "concurrent or boundar or overlap or capacity"
```

## If the full suite hangs again
Do not kill it blind. Run it with `pytest --timeout=300` (or `py-spy dump --pid <pytest pid>`), copy the traceback
into `docs/TEST_STATUS.md` under "Stalled run", then kill. The earlier stall is unreproduced; the suspicion is
row-lock tests contending under the shim.

## 10. Phase 5: automatic outbox drain (UNRUN)
Batch creation after `harvest.completed`, with Celery beat draining the outbox on its 10 s interval, no manual drain: complete a harvest through `POST /api/v1/plans/{id}/complete-harvest/` and expect a residue batch within about 10 s with no `drain_outbox()` call. Status wording until this is run: "batch creation verified with a manual drain; automatic drain unverified."

## 11. Payment ledger trigger and CHECK on the real image
Run `pytest tests/test_money.py -q` under compose. The local shim is genuine PostgreSQL 16 and already runs the trigger and CHECK (the raw-SQL overpayment test passes there), so this step only confirms the same on the PostGIS image. Expected: all pass, including `test_the_database_itself_refuses_an_overpayment_that_bypasses_the_service_layer`.
