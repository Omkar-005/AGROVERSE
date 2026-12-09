# Blockers

## Open

1. **No Docker on the dev machine** (user is installing Docker Desktop). `make up`, `make test` and the **real** environment in TEST_STATUS.md are unverified until it exists. Nothing else substitutes for it.
2. **This Windows machine's Application Control policy blocks unsigned native code.** Consequences found by trying:
   - `pip.exe`, Rolldown's `.node` binding (Vite 8/Vitest 5), `psycopg-binary`'s `.pyd`: blocked.
   - PostGIS 3.7 `postgis-3.dll` (OSGeo bundle, downloaded and verified intact, 84 MB): **blocked**. Even `btree_gist.dll` from the EDB PostgreSQL zip is blocked, though `postgres.exe` itself runs (signed).
   - So no PostGIS and no `btree_gist` locally, whatever is downloaded. The Phase 3 booking EXCLUDE constraint (needs `btree_gist`) can only be verified under Docker.
   - Workarounds used: GDAL/GEOS DLLs from the `pyogrio`/`shapely` wheels (these load), pure-Python `psycopg` with the EDB `libpq.dll`, a verification shim (see TEST_STATUS.md), and a scratch Vite 6 toolchain for the frontend.
3. **Spatial SQL is unverified** (`ST_DWithin`/`ST_Distance` in `coordination.geo.within_km`, used by `kisanmandi.services.match_listings`, and the GIST indexes Django creates on geography columns). The scoring logic itself is tested via the pure-Python path.
4. **Celery broker URL scheme.** Valkey is wire-compatible with Redis, so Celery uses `redis://` plus the BSD-licensed `redis` client. No vendor account involved.

## Interfaces written instead of vendor integrations

- **SMS/OTP delivery:** `core.otp.OTPBackend`; the console backend prints the code. No SMS provider is wired.
- **Push notifications:** in-app `Notification` always; optional self-hosted ntfy via `NTFY_BASE_URL` (no account).
- **Payments:** no gateway. `PaymentRecord` holds a UPI reference the parties type in; the seller acknowledges.
- **Map tiles:** Leaflet uses openstreetmap.org tiles directly (no key). OSM's usage policy discourages heavy production use; self-host tiles before launch.
