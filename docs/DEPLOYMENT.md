# Deploying AGROVERSE

One server, Docker Compose, no vendor account. This file is the whole runbook.

Read the last section first if you are deciding whether to put real farmers on this.

## What you need

- A Linux host with Docker and the Compose plugin. 2 vCPU and 4 GB RAM is enough for a pilot.
- A domain name pointing at it.
- Something terminating TLS in front: Caddy, nginx, or a load balancer. The stack listens on
  plain HTTP on one port and expects to sit behind it.

## First deploy

```bash
git clone https://github.com/Omkar-005/AGROVERSE.git
cd AGROVERSE
cp .env.example .env
```

Fill in the production block of `.env`. Three values have no default and the application will
refuse to start without them:

```bash
python3 -c "import secrets; print('DJANGO_SECRET_KEY=' + secrets.token_urlsafe(64))" >> .env
# then edit .env and set DJANGO_ALLOWED_HOSTS and POSTGRES_PASSWORD
```

Then:

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml exec backend python manage.py seed_schemes
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

Migrations run automatically when the backend container starts. `seed_schemes` loads the scheme
registry from the sources recorded in `SCHEME_SOURCES.md`; it is safe to re-run.

Check it came up:

```bash
curl -fsS http://localhost:8080/api/v1/healthz/ | python3 -m json.tool
```

`{"status": "ok", "checks": {"database": "ok", "cache": "ok"}}` and nothing else is healthy. The
endpoint returns 503 if either check fails, so a load balancer can use it directly.

## TLS in front

The simplest terminator, with automatic certificates:

```caddy
agroverse.example.in {
    reverse_proxy localhost:8080
}
```

Caddy sets `X-Forwarded-Proto` and `X-Forwarded-For` itself. **Whatever you use must set both on
every request.** Django decides its HTTPS behaviour from the first, and counts per-source rate
limits using the second; a terminator that does not set them makes every caller look like one
address and every request look like plain HTTP.

## Updating

```bash
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

The backend container migrates on start. Check the health endpoint afterwards. Roll back by
checking out the previous tag and running the same command; a migration that has already applied
is not undone by this, so take a backup first (below) if the release contains one.

## Backups

Nothing here is backed up for you. The database is the only thing that cannot be rebuilt from the
repository, and `private_media` holds farmer documents.

```bash
# Database, daily. Keep these off this machine.
docker compose -f docker-compose.prod.yml exec -T db \
  pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > "backups/agroverse-$(date +%F).dump"

# Farmer documents
docker run --rm -v agroverse_private_media:/data -v "$PWD/backups:/out" alpine \
  tar czf "/out/private-media-$(date +%F).tar.gz" -C /data .
```

**On Windows with Docker Desktop**, `scripts/backup.ps1` does the database part: it dumps inside the
container (PowerShell's `>` corrupts binary files, so the bash line above must not be used there),
checks the archive is readable, and keeps the newest 7. Run it by hand, or daily:

```powershell
schtasks /Create /SC DAILY /ST 22:00 /TN "AGROVERSE backup" /TR "powershell -ExecutionPolicy Bypass -File C:\Users\admin\Downloads\AGROVERSE\scripts\backup.ps1"
```

`backups/` is in `.gitignore` because a dump holds farmer data. Copy the files off this machine
(another drive or cloud storage you control); a backup on the same disk dies with it.
UNVERIFIED on Windows: the same `pg_dump -Fc -f` / `pg_restore -l` commands were run against
PostgreSQL in the build sandbox, the PowerShell wrapper was not.

Restoring a dump:

```bash
docker compose -f docker-compose.prod.yml exec -T db \
  pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < backups/agroverse-DATE.dump
```

**Test the restore before you need it.** A backup nobody has restored is a hope, not a backup.

## Operating it

```bash
# Logs. Everything is structured lines on stdout; there is no log file to rotate.
docker compose -f docker-compose.prod.yml logs -f backend
docker compose -f docker-compose.prod.yml logs -f worker beat

# Is the outbox draining? A number that keeps climbing means beat or the worker is stuck.
docker compose -f docker-compose.prod.yml exec backend python manage.py shell -c \
  "from coordination.models import CoordinationEvent; print(CoordinationEvent.objects.filter(processed_at__isnull=True).count())"
```

**Never run two `beat` containers.** A second scheduler double-fires every periodic task, which
here means the outbox drains twice and residue batches can be created twice. The compose file
pins it to one replica; do not scale it.

Scaling the web tier is `WEB_CONCURRENCY` in `.env` (gunicorn workers) and
`docker compose -f docker-compose.prod.yml up -d --scale worker=N` for background work.

## Security notes

`config/settings/prod.py` refuses to start on a misconfiguration rather than starting insecurely:
a short or default secret key, a missing or wildcard `DJANGO_ALLOWED_HOSTS`, or a `CACHE_URL`
still pointing at the per-process cache. That last one matters more than it looks: throttle
tallies live in the cache, so a per-process cache gives every gunicorn worker its own count and
multiplies every rate limit by the number of workers.

Rate limits are per source and sit on top of the per-account PIN lockout in `core/pin.py`:

| Scope | Default | What it stops |
|---|---|---|
| `register` | 10/min | one source creating accounts in bulk |
| `pin_login` | 10/min | guessing PINs across many usernames |
| `anon` | 60/min | everything else unauthenticated |
| `user` | 600/min | a runaway client |

Farmer documents are never served directly. Django issues signed, expiring URLs, and every admin
read of a farmer document writes an `AuditLog` row with a reason code.

## Signing in: username + PIN, no SMS

There is no phone number and no SMS anywhere. A person registers with a name, a role, a username
(any text, 1 to 40 characters) and a 6 digit PIN, and signs in with the username and PIN. Five wrong
PINs lock that account for 15 minutes (`PIN_MAX_FAILED`, `PIN_LOCK_MINUTES`).

**First platform admin** (nobody can reset PINs until one exists). The command asks for the PIN, nothing is echoed:

```
docker compose -f docker-compose.prod.yml exec backend python manage.py create_app_admin <username>
```

**A forgotten PIN** is reset by a platform admin: sign in, open **PIN reset**, enter the person's
username, and pass them the temporary PIN shown once. They must choose their own PIN at their next
sign-in. The reset is recorded in the audit log (reason `SUPPORT_REQUEST`).

**Accounts made before this change** have no username and cannot sign in; they must register again.

**Evaluator demo accounts**, off by default: set `DEMO_LOGIN_ENABLED=true` (and optionally
`DEMO_LOGIN_PIN`) in `.env`, run `seed_demo`, and the seeded accounts (`demo_farmer_1` and so on)
sign in with the shared demo PIN. It never accepts that PIN for a real account. Leave it off on any
deployment that holds real farmers.

## Demo script

`make smoke` was run against the production compose stack on 2026-12-16 and passed 28/28 steps
(see `docs/TEST_STATUS.md`). The click path below has **not** been walked by a person on a phone;
do that before showing it to anyone.

Everything below is **demo data** (`is_demo_data=True`, API field included; the UI shows a "demo
data, not real records" notice). None of it is a real farmer, buyer, price or order. Seed it with
`make seed` (dev compose) or, on the production stack:

```bash
for c in seed_schemes seed_demo seed_market seed_equipment seed_demo_enrichment; do
  docker compose -f docker-compose.prod.yml exec backend python manage.py $c
done
```

`seed_demo_enrichment` adds one crop plan per seeded farmer, a procurement requirement for each of the first two demo agri buyers, and two confirmed sample orders with acknowledged partial-payment records. It is additive and idempotent; it does not create accounts, change credentials, or touch non-demo rows. Run it after `seed_demo` and `seed_market`.

`make smoke` (alias for `python3 scripts/smoke_prod.py [URL]`, default `http://localhost:8080`)
registers two throwaway users with random usernames, so it adds non-demo rows: run it on a
disposable stack, not the demo one. It prints the HTTP status of every step and exits non-zero on
the first failure. It does not cover the admin-read audit row; check that by hand (step 7).

### Demo accounts (username + the shared demo PIN, never SMS)

Needs `DEMO_LOGIN_ENABLED=true`. Usernames are `demo_<role>_<n>`; the sign-in PIN is `DEMO_LOGIN_PIN`.
While enabled, `GET /api/v1/auth/demo-accounts/` lists up to two accounts per role.

| Role | Usernames | Count |
|---|---|---|
| Farmer | `demo_farmer_1` to `demo_farmer_100` | 100 (Nashik) |
| FPO admin | `demo_fpo_1` | 1 |
| Agri buyer | `demo_buyer_1` to `demo_buyer_3` | 3 |
| Machinery provider | `demo_machine_1` to `demo_machine_5` | 5 |
| Labour provider | `demo_labour_1` to `demo_labour_4` | 4 |

`demo_industry_1` and `demo_industry_2` (industrial buyer) exist but the role has no screens and cannot
be registered; do not demo it.

### Five-minute click path (phone width, Marathi)

Open Chrome DevTools at 360px wide and set the language to Marathi first.

1. **0:00 Sign in** as farmer `demo_farmer_1` with the demo PIN. Show username + PIN, no phone, no SMS.
2. **0:45 Market > Listings** (`/listings`): open an onion listing, show the photos sheet.
3. **1:30 Buyer side:** second window, buyer `demo_buyer_1`; make an offer. Back as farmer: **Offers**
   (`/offers`), accept it. An order appears.
4. **2:15 Orders** (`/orders/:id`): confirm, then as the buyer record a payment; the seller
   acknowledges. Say plainly: no gateway, a payment *record* with a UPI reference.
5. **3:00 Equipment** (`/equipment`): find a tractor near Nashik; show the list fallback under the map.
6. **3:45 Crop plans** (`/plans`): one plan with dependent bookings.
7. **4:15 Schemes** (`/schemes`): the list, the three-valued answer, "apply on the government
   portal". Point out MahaDBT is absent because its status is unverified. As a platform admin, read
   a farmer document (`/documents`) and show the `AuditLog` row it wrote.
8. **4:45 Close:** `/api/v1/healthz/` and the invariants slide. Do **not** mention a voice assistant.

360px Marathi screens to have open and ready: Home, Listings, Photos sheet, Offers, Order detail,
Equipment (map and list), Plans, Schemes list and detail, Documents. Screenshots already on file are
under `docs/screenshots/` and indexed in `docs/TEST_STATUS.md`.

## Before real farmers use this

Honest list. The platform is feature-complete and tested; these are the things that are not
code, and shipping without them would be shipping a demo with real people's data in it.

1. **There is no phone verification.** Anyone can register any username, and a forgotten PIN needs a platform admin to reset it. A public launch needs a recovery path that scales without an administrator.
2. **The Marathi and Hindi have not been reviewed by a native speaker.** The strings are in
   `docs/i18n_review.md`. Tests prove every key exists in all three languages and that none leak
   to the screen; nothing proves the wording is right.
3. **No penetration test and no load test.** The invariants are proven under concurrency in CI
   and the rate limits are tested, but nobody has attacked this or measured it under load.
4. **No pilot has run.** Every impact figure in the submission is a published baseline, not a
   measured result, and the documentation says so.
5. **Scheme data goes stale.** Each scheme in `SCHEME_SOURCES.md` carries the date it was read
   and, where the facts move seasonally, a re-check date. Re-read them before each season rather
   than trusting the registry indefinitely. PMFBY cut-off dates and Maharashtra's notified crops
   are the first to change.
6. **Nothing is backed up until you set up the job above.**
