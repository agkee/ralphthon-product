#!/bin/bash
set -euo pipefail

export PYTHONDONTWRITEBYTECODE=1

PROJECT_DIR="${1:-}"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

run_step() {
  local label="$1"
  shift
  echo
  echo "==> $label"
  "$@"
}

cd "$ROOT_DIR"

run_step "Python unit tests" python3 -m unittest discover -s tests -p 'test_*.py'
run_step "Shell syntax" bash -n \
  ralph-bootstrap.sh \
  ralph-dashboard.sh \
  ralph-check.sh \
  workflows/codex/init-intent.sh \
  workflows/codex/init-plan.sh \
  workflows/codex/loop.sh \
  workflows/claude/init-intent.sh \
  workflows/claude/init-plan.sh \
  workflows/claude/loop.sh
run_step "Dashboard JavaScript syntax" node --check src/ralph/ui/app.js
run_step "Task context CLI smoke" env PYTHONPATH=src python3 -m ralph.task_context --help
run_step "Dashboard CLI smoke" env PYTHONPATH=src python3 -m ralph.dashboard --help

if [[ -n "$PROJECT_DIR" ]]; then
  run_step "State repair" env PYTHONPATH=src python3 -m ralph.state_repair "$PROJECT_DIR"
  run_step "Environment inventory" env PYTHONPATH=src python3 -m ralph.env_inventory "$PROJECT_DIR"
  run_step "Requirements inventory" env PYTHONPATH=src python3 -m ralph.requirements_inventory "$PROJECT_DIR"
  run_step "Skill routing sync" env PYTHONPATH=src python3 -m ralph.skill_router "$PROJECT_DIR"
  run_step "State validation" env PYTHONPATH=src python3 -m ralph.state_validator "$PROJECT_DIR"
  run_step "Evaluator refresh" env PYTHONPATH=src python3 -m ralph.evaluator "$PROJECT_DIR"
  run_step "Current-task brief refresh" env PYTHONPATH=src python3 -m ralph.task_context "$PROJECT_DIR"
fi

echo
echo "Manual checklist:"
echo "- Review documentation affected by the change and update it when behavior, commands, metrics, or file formats changed."
echo "- Confirm score changes are still mathematically correct in intent.md, graph.md, run-state.md, and evaluator.md."
echo "- If the PRD has FR entries, confirm every extracted FR is covered by the initial commitment task pool."
echo "- If a story uses skill=..., confirm .ralph/skills/<skill>/SKILL.md exists and current-task.md points to it."
echo "- If the dashboard changed, reload it and verify live evaluator values match the displayed metrics and warnings."
