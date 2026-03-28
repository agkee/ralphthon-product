#!/bin/bash
set -euo pipefail

export PYTHONDONTWRITEBYTECODE=1

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <iterations> [project_dir]"
  exit 1
fi

ITERATIONS="$1"
PROJECT_DIR="${2:-$PWD}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"
PROMPT_FILE="$SCRIPT_DIR/prompt.txt"
RECOVERY_PROMPT_FILE="$ROOT_DIR/workflows/shared/recovery-prompt.txt"
ENV_LOADER="$ROOT_DIR/workflows/shared/load-env.sh"
RALPH_DIR="$PROJECT_DIR/.ralph"

# Check Building Toward confirmation before starting
if [[ -f "$RALPH_DIR/intent.md" ]]; then
  if grep -q "Confirmed: false" "$RALPH_DIR/intent.md" 2>/dev/null; then
    echo ""
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║  Building Toward has not been confirmed.                    ║"
    echo "║                                                            ║"
    echo "║  Review the ## Building Toward section in:                 ║"
    echo "║  $RALPH_DIR/intent.md                                      ║"
    echo "║                                                            ║"
    echo "║  Change 'Confirmed: false' to 'Confirmed: true'            ║"
    echo "║  after reviewing the Statement, Analysis, and Open         ║"
    echo "║  Questions. Edit anything that doesn't match your intent.  ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo ""
    exit 1
  fi
fi

PROJECT_SLUG="$(basename "$PROJECT_DIR" | tr '[:upper:]' '[:lower:]' | tr -cs '[:alnum:]' '-')"
RESULT_FILE="$(mktemp "/tmp/ralph-loop-${PROJECT_SLUG}.XXXXXX")"
AGENT_TIMEOUT_SECONDS="${RALPH_AGENT_TIMEOUT_SECONDS:-1800}"
RECOVERY_TIMEOUT_SECONDS="${RALPH_RECOVERY_TIMEOUT_SECONDS:-600}"
INTERRUPTED_LOOP_MODE="${RALPH_INTERRUPTED_LOOP_MODE:-repair}"
MAX_CONSECUTIVE_PREFLIGHT_FAILURES="${RALPH_MAX_CONSECUTIVE_PREFLIGHT_FAILURES:-3}"
LAST_RUN_EXIT_CODE=0
RECOVERY_ATTEMPTS=0
CONSECUTIVE_FAST_FAILURES=0
MAX_CONSECUTIVE_FAST_FAILURES="${RALPH_MAX_CONSECUTIVE_FAST_FAILURES:-3}"
FAST_FAILURE_THRESHOLD_SECONDS="${RALPH_FAST_FAILURE_THRESHOLD:-30}"

cleanup() {
  rm -f "$RESULT_FILE"
}

trap cleanup EXIT

# shellcheck disable=SC1090
source "$ENV_LOADER"
load_ralph_project_env "$PROJECT_DIR"

PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
  python3 -m ralph.progress_tracker ensure "$PROJECT_DIR" >/dev/null

mkdir -p "$RALPH_DIR"

for file in intent.md plan.md environment.md graph.md run-state.md evaluator.md; do
  if [[ ! -f "$RALPH_DIR/$file" ]]; then
    echo "Missing required Ralph state file: $RALPH_DIR/$file" >&2
    echo "See docs/codex-workflow.md for the expected setup." >&2
    exit 1
  fi
done

LOOP_PROMPT="$(cat "$PROMPT_FILE")"
RECOVERY_PROMPT="$(cat "$RECOVERY_PROMPT_FILE")"

repair_state() {
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.validation_gate --reconcile-only "$PROJECT_DIR" >/dev/null
}

refresh_evaluator() {
  repair_state
}

refresh_task_context() {
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.task_context "$PROJECT_DIR" >/dev/null
}

recover_interrupted_state() {
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.interruption_recovery --mode "$INTERRUPTED_LOOP_MODE" "$PROJECT_DIR"
}

validate_state() {
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.validation_gate --validate-only "$PROJECT_DIR"
}

current_iteration_value() {
  python3 - "$RALPH_DIR/run-state.md" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text() if Path(sys.argv[1]).exists() else ""
match = re.search(r"## Current\n(?P<body>.*?)(?:\n## |\Z)", text, re.DOTALL)
body = match.group("body") if match else text
iteration = re.search(r"- Iteration:\s*(\d+)", body)
print(iteration.group(1) if iteration else "0")
PY
}

current_contract_utility() {
  python3 - "$RALPH_DIR/run-state.md" "$RALPH_DIR/intent.md" <<'PY'
import re
import sys
from pathlib import Path

run_state = Path(sys.argv[1]).read_text() if Path(sys.argv[1]).exists() else ""
intent = Path(sys.argv[2]).read_text() if Path(sys.argv[2]).exists() else ""

utility_match = re.search(r"- Contract utility:\s*([\d.]+)", run_state)
utility = float(utility_match.group(1)) if utility_match else 0.0

threshold_match = re.search(r"- Contract threshold:\s*([\d.]+)", intent)
threshold = float(threshold_match.group(1)) if threshold_match else 0.9

print(f"{utility:.3f} {threshold:.3f}")
PY
}

current_brief_story_value() {
  python3 - "$RALPH_DIR/current-task.md" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text() if Path(sys.argv[1]).exists() else ""
match = re.search(r"- Selected story:\s*`?([^`\n]+)?`?", text)
story = (match.group(1).strip() if match and match.group(1) else "").strip()
print(story)
PY
}

timestamp_now() {
  python3 - <<'PY'
from datetime import datetime
print(datetime.now().astimezone().isoformat(timespec="seconds"))
PY
}

epoch_now() {
  python3 - <<'PY'
import time
print(f"{time.time():.3f}")
PY
}

duration_since() {
  python3 - "$1" <<'PY'
import sys
import time
start = float(sys.argv[1])
print(f"{max(0.0, time.time() - start):.1f}")
PY
}

emit_loop_log() {
  local message="$1"
  echo "$message"
}

record_loop_stage() {
  local iteration="$1"
  local phase="$2"
  local status="$3"
  local note="$4"
  local duration="${5:-}"
  local log_message="[Ralph][iter $iteration][$phase][$status] $note"
  if [[ -n "$duration" ]]; then
    log_message="$log_message (${duration}s)"
  fi
  emit_loop_log "$log_message"
  if [[ -n "$duration" ]]; then
    PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
      python3 -m ralph.progress_tracker note-loop-stage "$PROJECT_DIR" "$iteration" "$phase" "$status" "$note" "$duration" >/dev/null
  else
    PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
      python3 -m ralph.progress_tracker note-loop-stage "$PROJECT_DIR" "$iteration" "$phase" "$status" "$note" >/dev/null
  fi
}

preflight() {
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.env_inventory "$PROJECT_DIR" >/dev/null
  repair_state
  validate_state
}

run_codex() {
  local prompt="$1"
  local timeout_seconds="${2:-$AGENT_TIMEOUT_SECONDS}"
  : > "$RESULT_FILE"
  local exit_code=0
  if PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.command_runner \
      --cwd "$PROJECT_DIR" \
      --timeout-seconds "$timeout_seconds" \
      --tee-file "$RESULT_FILE" \
      -- codex exec \
      -C "$PROJECT_DIR" \
      --skip-git-repo-check \
      --full-auto \
      "$prompt"; then
    exit_code=0
  else
    exit_code=$?
  fi
  LAST_RUN_EXIT_CODE=$exit_code
  return "$exit_code"
}

attempt_recovery() {
  local reason="$1"
  local recent_log
  local recovery_started_epoch
  local recovery_duration
  recent_log="$(tail -n 120 "$RESULT_FILE" 2>/dev/null || true)"

  if [[ "$RECOVERY_ATTEMPTS" -ge 1 ]]; then
    record_loop_stage "$DISPLAY_ITERATION" "recovery" "skipped" "recovery_limit_reached_for_${reason}"
    return 1
  fi
  RECOVERY_ATTEMPTS=$((RECOVERY_ATTEMPTS + 1))
  recovery_started_epoch="$(epoch_now)"

  record_loop_stage "$DISPLAY_ITERATION" "recovery" "start" "$reason"
  if run_codex "$RECOVERY_PROMPT

Failure reason: $reason

Recent loop log:
$recent_log" "$RECOVERY_TIMEOUT_SECONDS"; then
    repair_state
    if validate_state; then
      recovery_duration="$(duration_since "$recovery_started_epoch")"
      record_loop_stage "$DISPLAY_ITERATION" "recovery" "ok" "state_recovered" "$recovery_duration"
      return 0
    fi
  fi
  recovery_duration="$(duration_since "$recovery_started_epoch")"
  if [[ "$LAST_RUN_EXIT_CODE" -eq 124 ]]; then
    record_loop_stage "$DISPLAY_ITERATION" "recovery" "timeout" "recovery_timed_out" "$recovery_duration"
  else
    record_loop_stage "$DISPLAY_ITERATION" "recovery" "error" "recovery_failed" "$recovery_duration"
  fi
  return 1
}

INTERRUPTED_SUMMARY="$(recover_interrupted_state)"
if [[ "$INTERRUPTED_SUMMARY" != "No interrupted Ralph loop detected" ]]; then
  echo "$INTERRUPTED_SUMMARY"
fi

COMPLETED_PASSES=0
ATTEMPT_COUNT=0
CONSECUTIVE_PREFLIGHT_FAILURES=0
MAX_TOTAL_ATTEMPTS=$((ITERATIONS * 3))

while (( COMPLETED_PASSES < ITERATIONS )); do
  if (( ATTEMPT_COUNT >= MAX_TOTAL_ATTEMPTS )); then
    emit_loop_log "Ralph stopped after ${ATTEMPT_COUNT} loop attempts without completing ${ITERATIONS} stories."
    emit_loop_log "Reason: exceeded max total attempts (${MAX_TOTAL_ATTEMPTS}) while recovering from repeated failures."
    exit 1
  fi
  ATTEMPT_COUNT=$((ATTEMPT_COUNT + 1))
  CURRENT_ITERATION="$(current_iteration_value)"
  DISPLAY_ITERATION=$((CURRENT_ITERATION + 1))
  RECOVERY_ATTEMPTS=0
  LOOP_STARTED_AT="$(timestamp_now)"
  LOOP_STARTED_EPOCH="$(epoch_now)"
  emit_loop_log "=== Ralph iteration $DISPLAY_ITERATION ==="
  emit_loop_log "Stories completed: ${COMPLETED_PASSES}/${ITERATIONS}"
  emit_loop_log "Loop attempt: ${ATTEMPT_COUNT}"
  emit_loop_log "Start time: $LOOP_STARTED_AT"
  emit_loop_log "Execution timeout: ${AGENT_TIMEOUT_SECONDS}s (recovery: ${RECOVERY_TIMEOUT_SECONDS}s)"
  record_loop_stage "$DISPLAY_ITERATION" "preflight" "start" "refreshing_state"

  PREFLIGHT_STARTED_EPOCH="$(epoch_now)"
  if ! preflight; then
    PREFLIGHT_DURATION="$(duration_since "$PREFLIGHT_STARTED_EPOCH")"
    record_loop_stage "$DISPLAY_ITERATION" "preflight" "error" "preflight_failed" "$PREFLIGHT_DURATION"
    if ! attempt_recovery "preflight_failed"; then
      CONSECUTIVE_PREFLIGHT_FAILURES=$((CONSECUTIVE_PREFLIGHT_FAILURES + 1))
      LOOP_ENDED_AT="$(timestamp_now)"
      LOOP_DURATION="$(duration_since "$LOOP_STARTED_EPOCH")"
      emit_loop_log "End time: $LOOP_ENDED_AT"
      emit_loop_log "Duration: ${LOOP_DURATION}s"
      emit_loop_log "Result: recovery_failed_before_execution"
      emit_loop_log "Consecutive preflight failures: ${CONSECUTIVE_PREFLIGHT_FAILURES}/${MAX_CONSECUTIVE_PREFLIGHT_FAILURES}"
      if (( CONSECUTIVE_PREFLIGHT_FAILURES >= MAX_CONSECUTIVE_PREFLIGHT_FAILURES )); then
        emit_loop_log "Ralph stopped to avoid an infinite fix loop."
        emit_loop_log "Reason: repeated preflight/recovery failures for iteration ${DISPLAY_ITERATION}."
        exit 1
      fi
      continue
    fi
  fi
  CONSECUTIVE_PREFLIGHT_FAILURES=0
  PREFLIGHT_DURATION="$(duration_since "$PREFLIGHT_STARTED_EPOCH")"
  record_loop_stage "$DISPLAY_ITERATION" "preflight" "ok" "state_ready" "$PREFLIGHT_DURATION"
  PASS_INDEX=$((COMPLETED_PASSES + 1))
  emit_loop_log "Execution pass: ${PASS_INDEX}/${ITERATIONS}"
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.progress_tracker note-loop-start "$PROJECT_DIR" "$DISPLAY_ITERATION" "$PASS_INDEX" "$ITERATIONS" >/dev/null
  TARGET_STORY="$(current_brief_story_value)"
  if [[ -n "$TARGET_STORY" ]]; then
    record_loop_stage "$DISPLAY_ITERATION" "selection" "ok" "story_${TARGET_STORY}"
  fi

  # Codex does not support @file references, so inline all state files
  # that Claude loads via @.ralph/*.md
  STATE_CONTEXT="$(printf '=== .ralph/current-task.md ===\n%s\n\n=== .ralph/intent.md ===\n%s\n\n=== .ralph/environment.md ===\n%s\n\n=== .ralph/graph.md ===\n%s\n\n=== .ralph/run-state.md ===\n%s\n\n=== .ralph/evaluator.md ===\n%s' \
    "$(cat "$RALPH_DIR/current-task.md" 2>/dev/null || true)" \
    "$(cat "$RALPH_DIR/intent.md" 2>/dev/null || true)" \
    "$(cat "$RALPH_DIR/environment.md" 2>/dev/null || true)" \
    "$(cat "$RALPH_DIR/graph.md" 2>/dev/null || true)" \
    "$(cat "$RALPH_DIR/run-state.md" 2>/dev/null || true)" \
    "$(cat "$RALPH_DIR/evaluator.md" 2>/dev/null || true)")"
  # If the current story has a skill file, include it in context
  SKILL_FILE="$(grep '^- Skill file:' "$RALPH_DIR/current-task.md" 2>/dev/null | sed 's/^- Skill file:\s*//' | tr -d '[:space:]')"
  if [[ -n "$SKILL_FILE" && -f "$PROJECT_DIR/$SKILL_FILE" ]]; then
    STATE_CONTEXT="$(printf '%s\n\n=== %s ===\n%s' \
      "$STATE_CONTEXT" \
      "$SKILL_FILE" \
      "$(cat "$PROJECT_DIR/$SKILL_FILE")")"
  fi
  EXECUTION_PROMPT="$(printf '%s\n\n%s' \
    "$STATE_CONTEXT" \
    "$LOOP_PROMPT")"
  record_loop_stage "$DISPLAY_ITERATION" "execution" "start" "agent_pass_started"
  EXECUTION_STARTED_EPOCH="$(epoch_now)"
  if ! run_codex "$EXECUTION_PROMPT" "$AGENT_TIMEOUT_SECONDS"; then
    EXECUTION_DURATION="$(duration_since "$EXECUTION_STARTED_EPOCH")"
    if [[ "$LAST_RUN_EXIT_CODE" -eq 124 ]]; then
      record_loop_stage "$DISPLAY_ITERATION" "execution" "timeout" "agent_pass_timed_out" "$EXECUTION_DURATION"
      record_loop_stage "$DISPLAY_ITERATION" "repair" "start" "normalizing_after_timeout"
      REPAIR_STARTED_EPOCH="$(epoch_now)"
      repair_state
      REPAIR_DURATION="$(duration_since "$REPAIR_STARTED_EPOCH")"
      record_loop_stage "$DISPLAY_ITERATION" "repair" "ok" "timeout_state_normalized" "$REPAIR_DURATION"
      VALIDATION_STARTED_EPOCH="$(epoch_now)"
      if validate_state; then
        VALIDATION_DURATION="$(duration_since "$VALIDATION_STARTED_EPOCH")"
        record_loop_stage "$DISPLAY_ITERATION" "validation" "ok" "state_valid_after_timeout" "$VALIDATION_DURATION"
      else
        VALIDATION_DURATION="$(duration_since "$VALIDATION_STARTED_EPOCH")"
        record_loop_stage "$DISPLAY_ITERATION" "validation" "error" "timeout_validation_failed" "$VALIDATION_DURATION"
      fi
      record_loop_stage "$DISPLAY_ITERATION" "evaluator" "ok" "live_metrics_refreshed_after_timeout" "$REPAIR_DURATION"
      LOOP_ENDED_AT="$(timestamp_now)"
      LOOP_DURATION="$(duration_since "$LOOP_STARTED_EPOCH")"
      emit_loop_log "End time: $LOOP_ENDED_AT"
      emit_loop_log "Duration: ${LOOP_DURATION}s"
      emit_loop_log "Result: timed_out"
      PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
        python3 -m ralph.progress_tracker note-loop-end "$PROJECT_DIR" "$DISPLAY_ITERATION" "$PASS_INDEX" "$ITERATIONS" "$LOOP_DURATION" "timed_out" "$TARGET_STORY" >/dev/null
      COMPLETED_PASSES=$((COMPLETED_PASSES + 1))
      continue
    fi
    record_loop_stage "$DISPLAY_ITERATION" "execution" "error" "agent_pass_failed" "$EXECUTION_DURATION"
    # Circuit breaker: detect rapid consecutive failures
    FAST_ENOUGH="$(python3 -c "print('yes' if float('$EXECUTION_DURATION') < float('$FAST_FAILURE_THRESHOLD_SECONDS') else 'no')")"
    if [[ "$FAST_ENOUGH" == "yes" ]]; then
      CONSECUTIVE_FAST_FAILURES=$((CONSECUTIVE_FAST_FAILURES + 1))
      if (( CONSECUTIVE_FAST_FAILURES >= MAX_CONSECUTIVE_FAST_FAILURES )); then
        emit_loop_log "Ralph stopped: ${CONSECUTIVE_FAST_FAILURES} consecutive rapid failures (each < ${FAST_FAILURE_THRESHOLD_SECONDS}s)."
        emit_loop_log "The agent is crashing immediately. Check the error output above or in $RESULT_FILE."
        emit_loop_log "Last agent output:"
        tail -n 20 "$RESULT_FILE" 2>/dev/null || true
        exit 1
      fi
    else
      CONSECUTIVE_FAST_FAILURES=0
    fi
    if ! attempt_recovery "iteration_execution_failed"; then
      LOOP_ENDED_AT="$(timestamp_now)"
      LOOP_DURATION="$(duration_since "$LOOP_STARTED_EPOCH")"
      emit_loop_log "End time: $LOOP_ENDED_AT"
      emit_loop_log "Duration: ${LOOP_DURATION}s"
      emit_loop_log "Result: recovery_failed_after_execution"
      PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
        python3 -m ralph.progress_tracker note-loop-end "$PROJECT_DIR" "$DISPLAY_ITERATION" "$PASS_INDEX" "$ITERATIONS" "$LOOP_DURATION" "execution_failed" "$TARGET_STORY" >/dev/null
      COMPLETED_PASSES=$((COMPLETED_PASSES + 1))
      continue
    fi
  fi
  EXECUTION_DURATION="$(duration_since "$EXECUTION_STARTED_EPOCH")"
  record_loop_stage "$DISPLAY_ITERATION" "execution" "ok" "agent_pass_finished" "$EXECUTION_DURATION"

  result="$(cat "$RESULT_FILE")"

  record_loop_stage "$DISPLAY_ITERATION" "repair" "start" "normalizing_state"
  REPAIR_STARTED_EPOCH="$(epoch_now)"
  repair_state
  REPAIR_DURATION="$(duration_since "$REPAIR_STARTED_EPOCH")"
  record_loop_stage "$DISPLAY_ITERATION" "repair" "ok" "state_normalized" "$REPAIR_DURATION"
  VALIDATION_STARTED_EPOCH="$(epoch_now)"
  if ! validate_state; then
    VALIDATION_DURATION="$(duration_since "$VALIDATION_STARTED_EPOCH")"
    record_loop_stage "$DISPLAY_ITERATION" "validation" "error" "post_iteration_validation_failed" "$VALIDATION_DURATION"
    if ! attempt_recovery "post_iteration_validation_failed"; then
      LOOP_ENDED_AT="$(timestamp_now)"
      LOOP_DURATION="$(duration_since "$LOOP_STARTED_EPOCH")"
      emit_loop_log "End time: $LOOP_ENDED_AT"
      emit_loop_log "Duration: ${LOOP_DURATION}s"
      emit_loop_log "Result: recovery_failed_after_validation"
      PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
        python3 -m ralph.progress_tracker note-loop-end "$PROJECT_DIR" "$DISPLAY_ITERATION" "$PASS_INDEX" "$ITERATIONS" "$LOOP_DURATION" "validation_failed" "$TARGET_STORY" >/dev/null
      COMPLETED_PASSES=$((COMPLETED_PASSES + 1))
      continue
    fi
    result="$(cat "$RESULT_FILE")"
  fi
  VALIDATION_DURATION="$(duration_since "$VALIDATION_STARTED_EPOCH")"
  record_loop_stage "$DISPLAY_ITERATION" "validation" "ok" "state_valid" "$VALIDATION_DURATION"

  record_loop_stage "$DISPLAY_ITERATION" "evaluator" "ok" "live_metrics_refreshed" "$REPAIR_DURATION"

  PROGRESS_STARTED_EPOCH="$(epoch_now)"
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.progress_tracker note-iteration "$PROJECT_DIR" >/dev/null
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.graph_snapshots snapshot "$PROJECT_DIR" "$DISPLAY_ITERATION" "$TARGET_STORY" >/dev/null 2>&1 || true
  PROGRESS_DURATION="$(duration_since "$PROGRESS_STARTED_EPOCH")"
  record_loop_stage "$DISPLAY_ITERATION" "progress" "ok" "checkpoint_recorded" "$PROGRESS_DURATION"

  LOOP_ENDED_AT="$(timestamp_now)"
  LOOP_DURATION="$(duration_since "$LOOP_STARTED_EPOCH")"

  if [[ "$result" == *"<promise>COMPLETE</promise>"* ]]; then
    # Check contract utility against threshold before accepting completion
    UTILITY_CHECK="$(current_contract_utility)"
    CURRENT_UTILITY="$(echo "$UTILITY_CHECK" | cut -d' ' -f1)"
    CONTRACT_THRESHOLD="$(echo "$UTILITY_CHECK" | cut -d' ' -f2)"
    UTILITY_MET="$(python3 -c "print('yes' if float('$CURRENT_UTILITY') >= float('$CONTRACT_THRESHOLD') else 'no')")"

    if [[ "$UTILITY_MET" == "no" ]]; then
      emit_loop_log "Agent declared COMPLETE but contract utility $CURRENT_UTILITY < threshold $CONTRACT_THRESHOLD — continuing"
      record_loop_stage "$DISPLAY_ITERATION" "completion" "rejected" "utility_below_threshold"
      emit_loop_log "End time: $LOOP_ENDED_AT"
      emit_loop_log "Duration: ${LOOP_DURATION}s"
      emit_loop_log "Result: completion_rejected"
      PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
        python3 -m ralph.progress_tracker note-loop-end "$PROJECT_DIR" "$DISPLAY_ITERATION" "$PASS_INDEX" "$ITERATIONS" "$LOOP_DURATION" "completion_rejected" "$TARGET_STORY" >/dev/null
      COMPLETED_PASSES=$((COMPLETED_PASSES + 1))
      continue
    fi

    FINAL_ITERATION="$(current_iteration_value)"
    emit_loop_log "End time: $LOOP_ENDED_AT"
    emit_loop_log "Duration: ${LOOP_DURATION}s"
    emit_loop_log "Result: complete"
    emit_loop_log "Contract utility $CURRENT_UTILITY >= threshold $CONTRACT_THRESHOLD — completion accepted"
    PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
      python3 -m ralph.progress_tracker note-loop-end "$PROJECT_DIR" "$DISPLAY_ITERATION" "$PASS_INDEX" "$ITERATIONS" "$LOOP_DURATION" "complete" "$TARGET_STORY" >/dev/null
    # Generate completion report comparing initial requirements to delivered outcomes
    REPORT_PATH=""
    if REPORT_PATH="$(PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" python3 -m ralph.completion_report report "$PROJECT_DIR" 2>/dev/null)"; then
      emit_loop_log "Completion report generated at .ralph/completion-report.md"
    fi
    echo "Ralph completed at iteration $FINAL_ITERATION after $PASS_INDEX loop pass(es)."
    if [[ -n "$REPORT_PATH" ]]; then
      echo "Completion report: $REPORT_PATH"
    fi
    exit 0
  fi

  emit_loop_log "End time: $LOOP_ENDED_AT"
  emit_loop_log "Duration: ${LOOP_DURATION}s"
  emit_loop_log "Result: continued"
  PYTHONPATH="$ROOT_DIR/src${PYTHONPATH:+:$PYTHONPATH}" \
    python3 -m ralph.progress_tracker note-loop-end "$PROJECT_DIR" "$DISPLAY_ITERATION" "$PASS_INDEX" "$ITERATIONS" "$LOOP_DURATION" "continued" "$TARGET_STORY" >/dev/null
  COMPLETED_PASSES=$((COMPLETED_PASSES + 1))
done

echo "Ralph stopped after $COMPLETED_PASSES stories completed without reaching completion."
