#!/usr/bin/env bash
# Runs one digest now, without waiting for Monday. Works while `npm start` is running.
set -euo pipefail
. "$(dirname "$0")/env.sh"
start_db
# A different broker port, so this does not clash with a running n8n.
N8N_RUNNERS_BROKER_PORT=5699 "$N8N" execute --id=pitwalldigest001
