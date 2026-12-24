#!/usr/bin/env bash
# Starts Postgres, the review service and n8n. Ctrl+C stops the service and n8n.
set -euo pipefail
. "$(dirname "$0")/env.sh"
start_db
.venv/bin/uvicorn app:app --app-dir service --host 127.0.0.1 --port "$SERVICE_PORT" &
service=$!
trap 'kill $service 2>/dev/null || true' EXIT
echo "Review page: http://localhost:$SERVICE_PORT    n8n: http://localhost:$N8N_PORT"
"$N8N" start
