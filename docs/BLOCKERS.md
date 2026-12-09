# Blockers

- **Docker not installed on the dev machine** (user installing Docker Desktop). `make up` and the full suite are unverified until it exists.
- **No local PostgreSQL/PostGIS.** A portable bundle download (OSGeo PostGIS 3.7 / PG16) is being attempted as a bonus path; OSGeo returned 502s. PostGIS-dependent tests cannot be run until Docker or the bundle is available.
