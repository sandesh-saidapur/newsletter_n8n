# Sourced by the other scripts: loads .env and derives settings.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
[ -f .env ] || { echo "No .env file. Run: npm run setup" >&2; exit 1; }
set -a; . ./.env; set +a

PG_BIN="${PG_BIN:-}"
if [ -z "$PG_BIN" ]; then
  if command -v pg_ctl >/dev/null; then PG_BIN="$(dirname "$(command -v pg_ctl)")"
  else PG_BIN="/Applications/Postgres.app/Contents/Versions/latest/bin"; fi
fi
[ -x "$PG_BIN/pg_ctl" ] || { echo "Postgres not found. Install Postgres.app or set PG_BIN." >&2; exit 1; }

PGDATA_DIR="$ROOT/.data/pg"
export DATABASE_URL="postgresql://pitwall:${PG_PASSWORD}@127.0.0.1:${PG_PORT}/pitwall"
export REVIEW_BASE_URL="http://localhost:${SERVICE_PORT}"

# n8n keeps everything inside the project and listens on localhost only.
export N8N_USER_FOLDER="$ROOT/.data/n8n"
export N8N_LISTEN_ADDRESS=127.0.0.1
export N8N_BLOCK_ENV_ACCESS_IN_NODE=false
export NODE_FUNCTION_ALLOW_BUILTIN=url
export N8N_DIAGNOSTICS_ENABLED=false
export N8N_PERSONALIZATION_ENABLED=false
export N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS=true
export GENERIC_TIMEZONE="${GENERIC_TIMEZONE:-$(readlink /etc/localtime | sed 's|.*/zoneinfo/||')}"
N8N="$ROOT/node_modules/.bin/n8n"

start_db() {
  "$PG_BIN/pg_ctl" -D "$PGDATA_DIR" status >/dev/null 2>&1 && return 0
  "$PG_BIN/pg_ctl" -D "$PGDATA_DIR" -l "$ROOT/.data/postgres.log" \
    -o "-p $PG_PORT -c listen_addresses=127.0.0.1 -c unix_socket_directories=''" -w start >/dev/null
}
