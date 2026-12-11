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

## Phase 6 scheme sourcing (2026-12-10)
- **PM-KISAN** (pmkisan.gov.in): fetch fails TLS certificate verification ("unable to verify the first certificate"). I did not bypass verification. Not seeded. Need: the guideline text read in a browser, or the certificate issue resolved.
- **PMFBY** (pmfby.gov.in): home page is a JavaScript shell (81 characters), no readable text or links. Not seeded. Needs a browser read or direct guideline URLs.
- **PM-KUSUM** (mnre.gov.in): home returns empty content; www host has a certificate hostname mismatch. No scheme page reached. Not seeded.
- **Crop Residue Management**: not on rkvy.da.gov.in, agriwelfare.gov.in or agrimachinery.nic.in as a scheme page. Likely on farmech.dac.gov.in (not read). Note SMAM 2026 Annexure-I does list residue equipment (stubble shaver etc.) under 4.1(a), so residue machinery is reachable through SMAM until the separate scheme is sourced. Not seeded as its own scheme.
- **SMAM / PDMC numeric small-and-marginal threshold**: not in the extracted guideline text. Rule left null; the profile cannot decide the 50/40 and 55/45 tiers until this is sourced (do not assume 2 ha).
- **MahaDBT mechanization**: subsidy percentages are not on the state pages. The state "GR" link serves the superseded central SMAM 2018-19 guideline. Percentages null. Portal reopening has no date, so status is "unknown": under the spec an unverified status keeps it out of all three groups until resolved.
- **PMKSY site staleness**: pages say "Last Update on: 12 Jun 2019". Decision needed: does "stale" mean site date or guideline date? Using the 2023 guideline date unless told otherwise.
- **PoCRA (Nanaji Deshmukh Krishi Sanjivani)**: MahaDBT notice says new applications moved to https://dbt-ndksp.mahapocra.gov.in (not read). Not seeded.
- **Not attempted yet**: KCC, Soil Health Card, MIDH, AIF, FPO scheme, PKVY, Namo Shetkari, Saur Krishi Pump, Vyaj Savlat, Falbag Lagvad, Apghat Suraksha.
- Tooling limit: official sites often return empty/JS pages or block the fetch layer; a human browser read may be faster for PM-KISAN, PMFBY and PM-KUSUM.

- (2026-12-10) eparlib.sansad.in refuses connections (ECONNREFUSED 164.100.166.186:443) from this environment, so the Lok Sabha size-class PDFs and any Parliament answers for PM-KISAN / PM-KUSUM could not be read. Size classes recorded as user-supplied. PIB (pib.gov.in) not yet tried.
- The SMAM/PDMC "small and marginal" blocker above is resolved by the user-supplied size classes (see DECISIONS.md), with the owned-vs-operational-area limitation.

- (2026-12-10) RESOLVED: size classes now cited to PIB PRID=2085181 (read in a browser; the fetch layer's 403 from pib.gov.in does not apply to a browser). eparlib.sansad.in still unreachable from this machine. PIB works for PM-KISAN / PM-KUSUM parameters via a browser read.

## Hosted PostGIS verification (opened 2026-12-11)
The EXCLUDE (double-booking) constraint, PostGIS ordering and the extensions test have still never executed: this machine has no PostGIS/btree_gist and no Docker. Plan agreed: a throwaway free Supabase project (PostGIS + btree_gist available), connection string in a gitignored `.env.test`, seed data only, run the full suite, then delete the project.
Status: **blocked on sign-in.** supabase.com is reachable from this machine (HTTP 200), but the Chrome profile is not signed in to Supabase and creating an account or signing in with saved credentials is the user's to do. Needed from Omkar: either sign in to Supabase in Chrome and tell me, or create a throwaway project and put its connection string in `backend/.env.test` (`DATABASE_URL=postgresql://...`). Until then the four skips stay, and `VERIFY_ON_DOCKER.md` steps 0-11 remain unrun.

## btree_gist and PostGIS cannot load locally: Application Control policy (2026-12-11)
Tried first, as agreed. The local server is PostgreSQL 16.10 and lists both extensions as available:
```
    name    | default_version
 btree_gist | 1.7
 postgis    | 3.7.0
```
but creating them fails:
```
CREATE EXTENSION IF NOT EXISTS btree_gist;
ERROR:  could not load library ".../pgx/pgsql/lib/btree_gist.dll": An Application Control policy has blocked this file.
CREATE EXTENSION postgis;   (scratch database)
ERROR:  could not load library ".../pgx/pgsql/lib/postgis-3.dll": An Application Control policy has blocked this file.
```
A Windows policy on this machine refuses to load these DLLs into the server. It is a security control, so no workaround was attempted (nothing copied, re-signed, compiled or downloaded). Consequence on this machine: those could not execute locally. RESOLVED by moving the proof to GitHub Actions (service container `postgis/postgis:16-3.4`, no native library loaded on this machine): all of it now runs and passes, see TEST_STATUS.md "Proven in CI". Still Docker-only (or a host where the policy allows it): VERIFY_ON_DOCKER.md steps 0-11, in particular the raw-insert EXCLUDE test, PostGIS ordering and the automatic outbox drain. Supabase remains an option only if Omkar chooses to create an account; not being pursued.

## Scheme data gaps after PM-KISAN / PM-KUSUM / PMFBY (2026-12-11)
- PM-KISAN: RESOLVED 2026-12-11. The full exclusion list was read from the scheme's own Operational Guidelines (revised as on 29.03.2020), cross-checked against PIB 1575610 and FAQ page 1; see SCHEME_SOURCES.md section 4. Remaining: whether the list was amended after 29.03.2020 is not known; the farmer profile does not yet capture the fields the exclusion checks need, so those checks stay UNKNOWN.
- PM-KUSUM: no end date, no per-farmer limits, no Maharashtra State share or application route in the releases read. Needed: MNRE guidelines of 17.01.2024 and the Maharashtra implementing agency page.
- PMFBY: Maharashtra's notified crops, cut-off dates, sum insured per hectare and insurer for the current season are not known; premium Table 1 RE-READ 2026-12-11 with the full right-hand column: the rate is 'X% of SI or Actuarial rate, whichever is less', not flat (corrected; cross-checked to PIB 1738233). The mirror of the 2023 guidelines refuses automated fetches (403) and was read only in Chrome by eye; its canonical Department host was unreachable earlier. A later revision of the guidelines may exist.
- PMFBY guideline text was read by hand from a PDF viewer, which is slower and error-prone for numbers: the figures used (2.0%, 1.5%, 5%, 15 July / 15 Dec / 15 Feb, 50:50 and 90:10, 25% and 30%) should be re-read by a second pair of eyes before they are seeded.
