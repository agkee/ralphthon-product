# Validation Checklist

Use this checklist after changing Ralph behavior, workflow scripts, metrics, or dashboard code.

## Quick command

Repo-only validation:

```bash
./ralph-check.sh
```

Repo plus a real target project:

```bash
./ralph-check.sh /path/to/project
```

## Automated checks

Run these every time:

1. Python tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

2. Shell syntax for Ralph wrappers

```bash
bash -n \
  ralph-bootstrap.sh \
  ralph-dashboard.sh \
  ralph-check.sh \
  workflows/codex/init-intent.sh \
  workflows/codex/init-plan.sh \
  workflows/codex/loop.sh \
  workflows/claude/init-intent.sh \
  workflows/claude/init-plan.sh \
  workflows/claude/loop.sh
```

3. Dashboard JavaScript syntax

```bash
node --check src/ralph/ui/app.js
```

4. CLI smoke for generated task context

```bash
PYTHONPATH=src python3 -m ralph.task_context --help
```

5. CLI smoke for dashboard server entrypoint

```bash
PYTHONPATH=src python3 -m ralph.dashboard --help
```

## Project-state checks

Run these when validating Ralph against a real target project:

1. Repair state into the current schema

```bash
PYTHONPATH=src python3 -m ralph.validation_gate --reconcile-only /path/to/project
```

2. Refresh environment readiness

```bash
PYTHONPATH=src python3 -m ralph.env_inventory /path/to/project
```

3. Refresh PRD/spec requirement inventory

```bash
PYTHONPATH=src python3 -m ralph.requirements_inventory /path/to/project
```

4. Refresh task-skill routing

```bash
PYTHONPATH=src python3 -m ralph.skill_router /path/to/project
```

5. Validate the Ralph state

```bash
PYTHONPATH=src python3 -m ralph.validation_gate /path/to/project
```

6. Recompute live evaluator output when you want the markdown report explicitly

```bash
PYTHONPATH=src python3 -m ralph.evaluator /path/to/project
```

7. Regenerate the minimal loop task brief

```bash
PYTHONPATH=src python3 -m ralph.task_context /path/to/project
```

## Manual checklist

Always review these before calling a change done:

- Update documentation when behavior, commands, files, metrics, or defaults changed.
- Validate that scores are properly calculated and used:
  - `Contract utility` matches weighted criterion scores in `intent.md`
  - `Opportunity pressure` and `Remaining graph value` match `evaluator.md`
  - `Divergence threshold` matches the configured thresholds and current contract utility
  - `Stable loops` reflects live evaluator logic instead of stale run-state values
- Check that the dashboard is showing live evaluator-backed values and warning when raw state differs.
- Check that the dashboard shows the `requirements.md` planning digest clearly:
  - primary `PRD.md` source when present
  - scanned spec files
  - extracted FR coverage against the commitment pool
  - summarized PRD context such as goals, non-goals, UX notes, and non-functional requirements
- Confirm `current-task.md` contains only the selected story and its details, not the full task pool.
- If a story uses `skill=...`, confirm `.ralph/skills/<skill>/SKILL.md` exists and `current-task.md` points to it.
- If the PRD exposes `FR-*` items, confirm `requirements.md` extracted them and every FR is covered by at least one commitment story in `plan.md`.
- Confirm `requirements.md` still carries the rest of the PRD/spec context:
  - product goals
  - non-goals
  - UX/interface notes
  - information architecture
  - non-functional requirements
- If `requirements.md` contains `FR-*` entries, confirm `intent.md` includes a functional-requirements completion criterion and that it has the uniquely highest weight.
- Confirm the repo does not accumulate tracked Python bytecode:
  - root `.gitignore` includes `__pycache__/` and `*.pyc`
  - Ralph wrappers run with `PYTHONDONTWRITEBYTECODE=1`
- Confirm task detail fields still survive init and reprioritization:
  - `title=`
  - `outcome=`
  - `acceptance=`
  - `source=`
  - `test_plan=`
- Confirm completed loops record story-specific verification evidence, not just repo-wide check totals:
  - `Story test updates`
  - `Verification commands`
- Confirm the validation gate can repair stale derived state locally before surfacing a hard validation failure.
- Confirm repeated preflight failures stop cleanly instead of retrying forever.
- If workflow prompts changed, make sure the loop still starts from fresh context and one small story.
- If graph or evaluator logic changed, verify a project with active opportunities and a project with discovery debt both render sensible metrics.
