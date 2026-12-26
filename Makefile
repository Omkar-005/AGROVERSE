COMPOSE ?= docker compose

.PHONY: up down logs test seed lint fmt migrate makemigrations shell smoke

up:  ## build and start the whole stack: postgis, valkey, backend, worker, frontend
	$(COMPOSE) up --build -d
	@echo "Frontend:  http://localhost:5173"
	@echo "API:       http://localhost:8000/api/v1/   Schema: http://localhost:8000/api/v1/schema/"

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f --tail=100

test:  ## full backend suite against real PostGIS
	$(COMPOSE) up -d --wait db valkey
	$(COMPOSE) run --rm --no-deps -e DJANGO_SETTINGS_MODULE=config.settings.test backend sh -c "ruff check . && pytest"

seed:  ## Nashik demo dataset (all rows flagged is_demo_data)
	$(COMPOSE) exec backend python manage.py seed_demo
	$(COMPOSE) exec backend python manage.py seed_market
	$(COMPOSE) exec backend python manage.py seed_equipment
	$(COMPOSE) exec backend python manage.py seed_demo_enrichment

smoke:  ## end-to-end journey against the PRODUCTION stack (passed 28/28 on 2026-12-16)
	python3 scripts/smoke_prod.py $(or $(SMOKE_URL),http://localhost:8080)

lint:
	$(COMPOSE) run --rm --no-deps backend ruff check .

fmt:
	$(COMPOSE) run --rm --no-deps backend ruff format .

migrate:
	$(COMPOSE) exec backend python manage.py migrate

makemigrations:
	$(COMPOSE) run --rm backend python manage.py makemigrations

shell:
	$(COMPOSE) exec backend python manage.py shell
