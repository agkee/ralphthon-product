# Codex Workflow

Ralph’s Codex workflow has two stages:

1. planning
2. looped execution

## Required project files

Ralph expects these files after bootstrap/init:

- `.ralph/intent.md`
- `.ralph/plan.md`
- `.ralph/environment.md`
- `.ralph/requirements.md`
- `.ralph/graph.md`
- `.ralph/run-state.md`
- `.ralph/evaluator.md`
- `progress.txt`

Before each loop pass, Ralph also generates:

- `.ralph/current-task.md`
- `.ralph/skills/` when task-specific skills are routed into the project

## Bootstrap

```bash
cd /Users/jeff/Dev/projects/ralph
./ralph-bootstrap.sh /path/to/project
```

## Provide environment variables

If the target project needs secrets during planning or execution, put them in:

```bash
/path/to/project/.env.ralph
```

Ralph loads env files in this order:

1. `.env.ralph`
2. `.env.local`
3. `.env`

Optional runtime controls:

- `RALPH_AGENT_TIMEOUT_SECONDS`: cap the main Codex pass per loop, default `1800`
- `RALPH_RECOVERY_TIMEOUT_SECONDS`: cap the recovery Codex pass, default `600`
- `RALPH_INTERRUPTED_LOOP_MODE`: recover from an ungraceful stop with either `repair` or `reset`, default `repair`
- `RALPH_MAX_CONSECUTIVE_PREFLIGHT_FAILURES`: stop after this many preflight/recovery failures in a row, default `3`

## Planning

```bash
./workflows/codex/init-intent.sh /path/to/project
```

The init wrapper:

- bootstraps the state
- generates `environment.md`
- generates `requirements.md` as the planning digest of the PRD/spec
- searches the project tree for `PRD.md` first and prefers it as the main PRD input
- syncs missing FR coverage and PRD context from `requirements.md` back into `plan.md`, `intent.md`, and `graph.md`, including launch-decision normalization for early scaffold work, landing-page insertion when needed, and non-zero initial opportunity scoring
- mirrors any shared task skills into `.ralph/skills/`
- validates the bootstrapped schema before planning
- runs the planning prompt
- repairs the result into the default schema
- fully validates FR coverage and contract/PRD alignment after planning
- regenerates `evaluator.md`
- syncs derived run-state metrics from the live evaluator back into `run-state.md`
- generates `current-task.md` so the first execution brief is ready immediately after init
- writes init lifecycle events into `progress.txt` as it goes, not just a single summary line at the end

## Loop execution

```bash
./workflows/codex/loop.sh 10 /path/to/project
```

The loop wrapper:

- refreshes `environment.md`
- runs a local reconcile pass that repairs schema drift, syncs `requirements.md` coverage back into `intent.md` and `plan.md`, mirrors skills, compacts the graph, refreshes `evaluator.md`, syncs derived run-state metrics, and rewrites `current-task.md`
- validates only after that reconcile pass, so stale derived fields do not trigger unnecessary recovery loops
- runs one fresh-context agent pass
- locally reconciles and validates again
- appends a checkpoint line to `progress.txt`
- emits loop start/end timing and stage milestones to both the terminal and `progress.txt`
- records per-stage durations for preflight, execution, local reconcile, validation, progress logging, and recovery
- bounds the main agent pass and the recovery pass with configurable timeouts so one slow story does not stall the harness indefinitely
- only execution passes count toward the requested loop total; preflight failures do not consume the loop budget
- repeated preflight failures are capped so Ralph cannot spin forever trying to repair the same validation problem
- auto-detects an unclosed prior loop from `progress.txt`, repairs and resyncs state, records that loop as `interrupted`, and regenerates `current-task.md` before starting new work

## What Codex should update each loop

Codex should update:

- `intent.md`
- `plan.md`
- `graph.md`
- `run-state.md`

It should treat:

- `environment.md` as the generated environment inventory
- `evaluator.md` as generated output
- `current-task.md` as the generated one-story execution brief
- `.ralph/skills/<skill>/SKILL.md` as an optional story-specific instruction file
- `progress.txt` as wrapper-managed progress history

## Verification

Verification results are recorded in `run-state.md`:

- unit tests
- integration tests
- end-to-end/browser checks
- build
- lint/typecheck
- manual/browser review
- story test updates
- exact verification commands

Each story in `plan.md` should include a `test_plan=` field, and Codex should treat that as part of the one-story execution brief from `current-task.md`. A story is not complete just because unchanged repo-wide checks still pass.
Prefer targeted verification that proves the current story. Broad build or browser sweeps are still appropriate for shared infrastructure changes or milestone loops, but they should not be the default on every tiny story.
If the selected story carries `skill=...`, Codex should read the referenced `.ralph/skills/<skill>/SKILL.md` before implementation and use it only for that story.

## Completion

Ralph is complete only when:

- the contract floor is satisfied
- commitment tasks are complete
- opportunity pressure is not above the divergence threshold
- remaining graph value is below the configured threshold
- the stability window is satisfied
