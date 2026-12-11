#!/usr/bin/env bash
# Migrate a FRESH empty database from zero and diff its schema against an existing (forward-migrated)
# database. Fails on any difference, and fails if either dump is empty or implausibly short: an
# empty dump compared with an empty dump is "identical" and proves nothing.
# Usage: PGPASSWORD=... scripts/verify_fresh_schema.sh <existing_db> [host] [port] [user]
set -euo pipefail
EXISTING=${1:?existing database name}; HOST=${2:-127.0.0.1}; PORT=${3:-5432}; USER_=${4:-agroverse}
FRESH="agro_fresh_$$"; MIN_LINES=${MIN_LINES:-3000}; MIN_TABLES=${MIN_TABLES:-50}; T=$(mktemp -d)
psql -h "$HOST" -p "$PORT" -U "$USER_" -d postgres -qc "create database $FRESH"
trap 'psql -h "$HOST" -p "$PORT" -U "$USER_" -d postgres -qc "drop database if exists $FRESH"' EXIT
POSTGRES_DB=$FRESH ${PYTHON:-python} manage.py migrate -v0
for d in "$EXISTING" "$FRESH"; do
  pg_dump -h "$HOST" -p "$PORT" -U "$USER_" --schema-only --no-owner --no-privileges "$d" | grep -vE '^.(un)?restrict ' > "$T/$d.sql"
  lines=$(wc -l < "$T/$d.sql"); tables=$(grep -c 'CREATE TABLE' "$T/$d.sql")
  echo "$d: $lines lines, $tables tables"
  [ "$lines" -ge "$MIN_LINES" ] || { echo "FAIL: dump of $d has only $lines lines (floor $MIN_LINES); refusing to compare"; exit 2; }
  [ "$tables" -ge "$MIN_TABLES" ] || { echo "FAIL: dump of $d has only $tables tables (floor $MIN_TABLES)"; exit 2; }
done
diff "$T/$EXISTING.sql" "$T/$FRESH.sql" && echo "IDENTICAL"
