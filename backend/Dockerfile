# Two targets from one file. `dev` is what docker-compose.yml builds; `prod` is what
# docker-compose.prod.yml builds, and differs in three ways that matter:
#   - it runs as a non-root user, so a compromised process cannot write to the image;
#   - it collects static files at build time, so a container starting at 3am does no work that
#     could fail;
#   - it carries no build toolchain, so nothing in the running image can compile.

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# GDAL and GEOS are required by django.contrib.gis. The slim image has neither.
# GDAL 3.9+ also closes the file and network access that Django warns about in gis.W001.
RUN apt-get update \
    && apt-get install -y --no-install-recommends gdal-bin libgdal-dev libgeos-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


FROM base AS dev
COPY . .
EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]


FROM base AS prod
# A fixed uid so a bind-mounted volume has predictable ownership on the host.
RUN useradd --create-home --uid 10001 agroverse
COPY --chown=agroverse:agroverse . .

# Static files are Django's own admin and DRF assets; WhiteNoise serves them. The farmer-facing
# SPA is a separate image served by nginx and never passes through Django.
# A throwaway key and host are enough for collectstatic, which touches neither; the real values
# come from the environment at run time, and prod.py refuses to start without them.
RUN DJANGO_SETTINGS_MODULE=config.settings.prod \
    DJANGO_SECRET_KEY="build-time-only-$(head -c 48 /dev/urandom | base64 | tr -d '\n=/+' )" \
    DJANGO_ALLOWED_HOSTS=build.invalid \
    CACHE_URL=redis://unused:6379/0 \
    python manage.py collectstatic --noinput --clear

# Farmer documents and listing photos are written here as uid 10001. docker-compose.prod.yml mounts a
# named volume over this path, and a new volume takes the ownership of the directory in the image,
# so create it owned by the app user. Without this every upload failed with PermissionError (500).
RUN mkdir -p /app/private_media && chown agroverse:agroverse /app/private_media

USER agroverse
EXPOSE 8000

# Two workers per core is the usual starting point; raise WEB_CONCURRENCY once there are real
# numbers to raise it against. --max-requests recycles workers so a slow leak cannot accumulate.
ENV WEB_CONCURRENCY=3
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py seed_schemes && python manage.py seed_demo && python manage.py seed_market && python manage.py seed_equipment && exec gunicorn config.wsgi:application \
--bind 0.0.0.0:${PORT:-8000} \
--workers ${WEB_CONCURRENCY} \
--timeout 60 \
--graceful-timeout 30 \
--max-requests 1000 \
--max-requests-jitter 100 \
--access-logfile - \
--error-logfile -"]
