#!/usr/bin/env bash
# Stops the project's Postgres. Stop n8n and the service with Ctrl+C.
set -euo pipefail
. "$(dirname "$0")/env.sh"
"$PG_BIN/pg_ctl" -D "$PGDATA_DIR" stop
