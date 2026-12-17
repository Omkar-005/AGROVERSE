# Setup

## With Docker (the supported path)

Prerequisites: Docker Desktop (or Docker Engine + Compose v2), Git. `make` is optional; every target below has a plain `docker compose` equivalent.

```sh
git clone https://github.com/Omkar-005/AGROVERSE.git
cd AGROVERSE
make up            # = docker compose up --build -d
```

`make up` starts PostGIS 16-3.4, Valkey 8, the Django backend (it runs `migrate` on start, which creates the `postgis` and `btree_gist` extensions and seeds the eight roles and the units), a Celery worker with beat, and the Vite dev server.

| What | Where |
|---|---|
| App | http://localhost:5173 |
| API | http://localhost:8000/api/v1/ |
| OpenAPI schema | http://localhost:8000/api/v1/schema/ (Swagger UI: `/api/v1/docs/`) |

Demo data (100 farmers, 1 FPO, 3 agricultural buyers, 2 industrial buyers, machinery providers, labour groups; every row `is_demo_data=true`):

```sh
make seed          # = docker compose exec backend python manage.py seed_demo
```

Sign-in is a username and a 6 digit PIN; there is no phone number, no SMS and no code. Register on
the sign-up screen, or switch the evaluator demo accounts on with `DEMO_LOGIN_ENABLED=true` in `.env`:
the seeded users are `demo_farmer_1` … `demo_farmer_100`, `demo_fpo_1`, `demo_buyer_1` … and they sign
in with `DEMO_LOGIN_PIN` (default `246810`). Create the first platform admin (who can reset a
forgotten PIN) with `docker compose exec backend python manage.py create_app_admin <username>`.

Run the tests (real PostGIS, Python 3.12):

```sh
make test          # ruff check + the whole pytest suite
```

Stop everything: `make down`. Wipe the database too: `docker compose down -v`.

## Without Docker (what the author's Windows machine had to do)

Only if you cannot run Docker. You need Python 3.12, PostgreSQL 16 **with PostGIS**, and the GDAL and GEOS libraries.

```sh
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\python -m pip
export POSTGRES_HOST=… POSTGRES_PORT=… POSTGRES_USER=… POSTGRES_PASSWORD=… POSTGRES_DB=…
export GDAL_LIBRARY_PATH=/path/to/libgdal GEOS_LIBRARY_PATH=/path/to/libgeos_c   # only if not auto-detected
python manage.py migrate && python manage.py seed_demo
python manage.py runserver
cd ../frontend && npm ci && npm run dev
```

The database user must be allowed to `CREATE EXTENSION` (a superuser, or `postgis` and `btree_gist` pre-installed as trusted).
