# AGROVERSE

AGROVERSE is an integrated AgriTech ecosystem connecting farmers, FPOs, buyers, and service providers through intelligent agricultural trade, shared machinery, harvest coordination, residue management, and government scheme discovery, building a sustainable and connected agricultural economy.

**Not implemented:** the voice assistant shown in the presentation slides. No code exists for it (D6).

One platform, five modules, one coordination layer, one database (Django 5 + React modular monolith).

| Module | Purpose | Status |
|---|---|---|
| kisanmandi | farmer-buyer marketplace | Phase 2 (built; verified on a Postgres shim, not yet under Docker) |
| khetisadhan | shared machinery and storage: catalogue, availability, geographic search, bookings with provider approval, storage capacity | Phase 3 (built; DB-level exclusion proof pending Docker, see docs/VERIFY_ON_DOCKER.md) |
| fasalmitra | crop plans: a harvest date tied to the sales, machinery and labour bookings that depend on it | Phase 4 (built; a date change flags dependent bookings for re-confirmation) |
| avsheshsetu | agricultural residue to industry | Phase 5 (built; batches traced to the harvest and farms they came from) |
| yojanamitra | government scheme discovery | Phase 6 (built; three-valued eligibility over 6 sourced schemes, never says "eligible") |

All six phases are built. The database integrity claims are proven in CI against a real PostGIS image, not asserted. See **[docs/TEST_STATUS.md](docs/TEST_STATUS.md)** for exactly what has and has not been run: nothing is described as passing unless it was.

## Quick start

```sh
git clone https://github.com/Omkar-005/AGROVERSE.git && cd AGROVERSE
make up      # postgis, valkey, backend, worker, frontend  ->  http://localhost:5173
make seed    # Nashik demo dataset, all rows flagged is_demo_data
make test    # ruff + full pytest suite against real PostGIS
```

Full steps and the no-Docker path: [docs/SETUP.md](docs/SETUP.md).

## Stack

Python 3.12, Django 5.2, DRF, simplejwt, drf-spectacular, Celery · PostgreSQL 16 + PostGIS 3.4 · Valkey · React 18, TypeScript, Vite, Tailwind, React Router, TanStack Query, React Hook Form, Zod, i18next (mr/hi/en), Leaflet · Docker Compose.
Everything is free and open source. **No vendor account, API key or paid tier is required.** Where a vendor would normally be needed there is an interface and a logging implementation instead:

- **Sign-in:** username + 6 digit PIN. No SMS and no phone number; an admin resets a forgotten PIN.
- **Notifications:** in-app only (the bell in the app). No SMS, email, push or third-party service. Written through the coordination outbox; read ones are deleted after 90 days by a daily celery beat task (`core.tasks.delete_old_read_notifications`, or `manage.py prune_notifications`).
- **Payments:** no gateway. A payment *record* with a self-entered UPI reference; instalments are allowed up to the order total, and the seller acknowledges receipt.
- **Maps:** OpenStreetMap tiles with no key; self-host tiles for heavy production use.

## Where things are

- [CLAUDE.md](CLAUDE.md): architecture rules (module boundaries, data rules, invariants, permissions)
- [docs/API.md](docs/API.md), [docs/DECISIONS.md](docs/DECISIONS.md), [docs/BLOCKERS.md](docs/BLOCKERS.md), [docs/TEST_STATUS.md](docs/TEST_STATUS.md)
- OpenAPI schema at `/api/v1/schema/`
