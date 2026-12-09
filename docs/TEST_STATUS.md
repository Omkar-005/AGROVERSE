# Test status

Every test, where it ran, and the result. Nothing is listed as passing unless it was run.

Environment of the runs below: Windows 11, Python 3.13.15 (the project pins 3.12 for Docker), no Docker. GDAL/GEOS come from the `pyogrio`/`shapely` wheels; PostgreSQL 16.10 runs from the EDB zip but **PostGIS is not installed**, so no DB-backed test has run.

## Backend (pytest)

| File | Tests | Ran? | Where | Result |
|---|---|---|---|---|
| `tests/test_auth.py` | 14 functions | **NO** | needs PostGIS + GDAL | not run |
| `tests/test_boundaries.py` | 17 collected (parametrised) | yes | local venv, `pytest -p no:django` | **17 passed** |
| `tests/test_documents.py` | 8 functions | **NO** | needs PostGIS + GDAL | not run |
| `tests/test_fpo_consent.py` | 14 functions | **NO** | needs PostGIS + GDAL | not run |
| `tests/test_geojson.py` | 23 collected (parametrised) | yes | local venv, real Django settings, GEOS from the shapely wheel, no DB | **23 passed** |
| `tests/test_outbox.py` | 8 functions | **NO** | needs PostGIS + GDAL | not run |
| `tests/test_ownership.py` | 11 functions | **NO** | needs PostGIS + GDAL | not run |
| `tests/test_permissions.py` | 8 functions | **NO** | needs PostGIS + GDAL | not run |
| `tests/test_roles_seed.py` | 3 functions | **NO** | needs PostGIS + GDAL | not run |
| `tests/test_seed.py` | 1 functions | **NO** | needs PostGIS + GDAL | not run |

`ruff check .`: ran locally, all checks passed. `ruff format`: applied.

`manage.py check`: ran, no issues (all ten apps). `makemigrations --check --dry-run`: ran, no drift. `manage.py spectacular --validate`: ran, 0 errors, 27 paths; the remaining warnings only concern path-parameter typing, which needs a database.

## Not run, and why

Every backend test other than the boundary test needs a database with PostGIS and the GDAL/GEOS libraries. Neither exists on this machine. They have **not** been run. They are expected to run under `make test` once Docker is available; until then treat them as unverified, including the migrations (see BLOCKERS.md).

## Frontend

| Check | Ran? | Where | Result |
|---|---|---|---|
| `tsc --noEmit` | yes | real project (TypeScript 7.0.2) and scratch copy (TypeScript 5) | exit 0 both |
| `vitest run` (3 files, 9 tests) | yes | scratch copy | **9 passed** |
| `vite build` | yes | scratch copy (Vite 6) | built, 181 modules |
| `vite build` / `vitest` with the pinned Vite 8 | **NO** | blocked here | see BLOCKERS.md |

The scratch copy uses the same source and the same versions of every runtime library as the real `package.json`. Only the build tooling differs (Vite 6, Vitest 3, esbuild-wasm, rollup wasm-node), because this machine's Application Control policy blocks native `.node` binaries.

## Invariant tests (concurrent IntegrityError)

Not written yet: they belong to the phases that create the models (listings: Phase 2; bookings: Phase 3; sale lots: Phase 2).
