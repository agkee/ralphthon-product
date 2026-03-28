#!/bin/bash
set -euo pipefail

# Phase 2: Full planning pipeline.
# Expects bootstrap and intent selection to have already run.
# Called from init-intent.sh after Building Toward is confirmed.

export PYTHONDONTWRITEBYTECODE=1

PROJECT_DIR="${1:-$PWD}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
PROMPT_FILE="$ROOT_DIR/workflows/shared/init-prompt.txt"
ENV_LOADER="$ROOT_DIR/workflows/shared/load-env.sh"
RALPH_DIR="$PROJECT_DIR/.ralph"
PROJECT_SLUG="$(basename "$PROJECT_DIR" | tr '[:upper:]' '[:lower:]' | tr -cs '[:alnum:]' '-')"
SNAPSHOT_FILE="$(mktemp "/tmp/ralph-init-${PROJECT_SLUG}.XXXXXX")"

cleanup() {
  rm -f "$SNAPSHOT_FILE"
}

trap cleanup EXIT

# Require confirmed Building Toward
if [[ ! -f "$RALPH_DIR/intent.md" ]] || ! grep -q "Confirmed: true" "$RALPH_DIR/intent.md" 2>/dev/null; then
  echo "Building Toward not confirmed. Run init-intent.sh first: $SCRIPT_DIR/init-intent.sh $PROJECT_DIR"
  exit 1
fi

# shellcheck disable=SC1090
source "$ENV_LOADER"
load_ralph_project_env "$PROJECT_DIR"

PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.progress_tracker ensure "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.progress_tracker note-init-start "$PROJECT_DIR" >/dev/null

record_init_stage() {
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.progress_tracker note-init-stage "$PROJECT_DIR" "$1" "$2" "$3" >/dev/null
}

PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.env_inventory "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.requirements_inventory "$PROJECT_DIR" >/dev/null
record_init_stage "inventory" "ok" "environment_and_requirements_generated"
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.state_repair "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.requirements_sync "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.skill_router "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.graph_compactor "$PROJECT_DIR" >/dev/null
record_init_stage "sync" "ok" "bootstrap_sync_complete"

PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.state_validator --mode bootstrap "$PROJECT_DIR"
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.evaluator "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.init_guard snapshot "$PROJECT_DIR" "$SNAPSHOT_FILE"
record_init_stage "preflight" "ok" "bootstrap_validation_complete"

INIT_PROMPT="$(cat "$PROMPT_FILE")"
record_init_stage "planning" "start" "agent_planning_started"

cd "$PROJECT_DIR"
echo "  Planning with ${RALPH_INIT_MODEL} (this may take a few minutes)..."
claude --dangerously-skip-permissions --permission-mode acceptEdits --model "$RALPH_INIT_MODEL" -p "$INIT_PROMPT"
record_init_stage "planning" "ok" "agent_planning_finished"

PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.state_repair "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.env_inventory "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.requirements_inventory "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.requirements_sync "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.skill_router "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.graph_compactor "$PROJECT_DIR" >/dev/null
record_init_stage "postprocess" "ok" "state_normalized"
if ! CHANGED_FILES="$(PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" python3 -m ralph.init_guard compare "$PROJECT_DIR" "$SNAPSHOT_FILE")"; then
  echo "Ralph init modified files outside .ralph/. Init is planning-only." >&2
  echo "$CHANGED_FILES" >&2
  exit 1
fi
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.state_validator "$PROJECT_DIR"
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.evaluator "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.run_state_sync "$PROJECT_DIR" >/dev/null
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.task_context "$PROJECT_DIR" >/dev/null
record_init_stage "finalize" "ok" "derived_state_synced"
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.completion_report snapshot "$PROJECT_DIR" >/dev/null
# Capture snapshot 0: the baseline graph BEFORE any iterations.
# The dashboard uses this to distinguish init-seeded nodes from runtime discoveries.
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.graph_snapshots snapshot "$PROJECT_DIR" 0 "init" >/dev/null 2>&1 || true
PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.progress_tracker note-init-complete "$PROJECT_DIR" >/dev/null
