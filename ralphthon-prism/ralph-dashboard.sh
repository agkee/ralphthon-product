#!/bin/bash
set -euo pipefail

export PYTHONDONTWRITEBYTECODE=1

PROJECT_DIR="${1:-$PWD}"
PORT="${2:-8765}"
HOST="${3:-127.0.0.1}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_LOADER="$ROOT_DIR/workflows/shared/load-env.sh"

# shellcheck disable=SC1090
source "$ENV_LOADER"
load_ralph_project_env "$PROJECT_DIR"

PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.dashboard "$PROJECT_DIR" --host "$HOST" --port "$PORT"
