#!/usr/bin/env bash
# One-time setup. Safe to run again (it re-imports the workflows).
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  password="$(openssl rand -hex 16)"
  sed -i.bak "s/^PG_PASSWORD=.*/PG_PASSWORD=$password/" .env && rm .env.bak
  echo "Created .env. Add your LLM_API_KEY to it before the first run."
fi
. scripts/env.sh

mkdir -p .data
[ -x "$N8N" ] || npm install --no-fund --no-audit
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r service/requirements-dev.txt

if [ ! -f "$PGDATA_DIR/PG_VERSION" ]; then
  pwfile="$(mktemp)"; trap 'rm -f "$pwfile"' EXIT
  printf '%s' "$PG_PASSWORD" > "$pwfile"
  "$PG_BIN/initdb" -D "$PGDATA_DIR" -U pitwall --pwfile="$pwfile" \
    --auth=scram-sha-256 -E UTF8 --locale=C >/dev/null
fi
start_db
export PGPASSWORD="$PG_PASSWORD"
pg=(-h 127.0.0.1 -p "$PG_PORT" -U pitwall)
"$PG_BIN/psql" "${pg[@]}" -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='pitwall'" | grep -q 1 \
  || "$PG_BIN/createdb" "${pg[@]}" pitwall
"$PG_BIN/psql" "${pg[@]}" -d pitwall -q -v ON_ERROR_STOP=1 -f db/schema.sql

# The database credential is generated from .env, so it never lands in git.
creds="$ROOT/.data/credentials.json"
(umask 077; cat > "$creds" <<JSON
[{"id":"pitwallpg0000001","name":"Pit Wall Postgres","type":"postgres",
  "data":{"host":"127.0.0.1","port":$PG_PORT,"database":"pitwall","user":"pitwall","password":"$PG_PASSWORD","ssl":"disable"}}]
JSON
)
"$N8N" import:credentials --input="$creds"
rm -f "$creds"
"$N8N" import:workflow --input=workflows/error-alert.json
"$N8N" import:workflow --input=workflows/pit-wall-digest.json
"$N8N" publish:workflow --id=pitwallerrors001
"$N8N" publish:workflow --id=pitwalldigest001
echo "Setup done. Next: npm start"
