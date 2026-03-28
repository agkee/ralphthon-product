# Claude Code Workflow

Ralph’s Claude Code workflow mirrors the Codex workflow:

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

- `RALPH_AGENT_TIMEOUT_SECONDS`: cap the main Claude pass per loop, default `1800`
- `RALPH_RECOVERY_TIMEOUT_SECONDS`: cap the recovery Claude pass, default `600`
- `RALPH_INTERRUPTED_LOOP_MODE`: recover from an ungraceful stop with either `repair` or `reset`, default `repair`
- `RALPH_MAX_CONSECUTIVE_PREFLIGHT_FAILURES`: stop after this many preflight/recovery failures in a row, default `3`

## Planning

```bash
./workflows/claude/init-intent.sh /path/to/project
```

## Loop execution

```bash
./workflows/claude/loop.sh 10 /path/to/project
```

The loop wrapper runs a local reconcile pass before validation so Claude starts from a single clean story brief instead of stale state.
That reconcile pass resyncs `requirements.md` coverage into `intent.md` and `plan.md`, mirrors skills, compacts the graph, refreshes `evaluator.md`, rewrites derived run-state metrics from the live evaluator, and regenerates `current-task.md`.
It now emits loop start/end timing and stage milestones to both the terminal and `progress.txt`.
It also records per-stage durations and bounds both the main agent pass and the recovery pass with configurable timeouts.
Only execution passes count toward the requested loop total, so repeated preflight failures do not burn through the loop budget.
Repeated preflight failures are capped so Ralph cannot spin forever trying to repair the same validation problem.
Before a new pass starts, it also checks `progress.txt` for an unclosed prior loop, repairs and resyncs the state, records that prior loop as `interrupted`, and regenerates `current-task.md`.
When a selected story carries `skill=...`, the loop also loads the mirrored `.ralph/skills/<skill>/SKILL.md` file for that story only.

The init wrapper generates `requirements.md` as the planning digest of the PRD/spec so FR coverage, non-goals, UX notes, non-functional requirements, launch decisions, V1 scope, and core user flow are all available during planning. It searches the project tree for `PRD.md` first and prefers it as the main PRD input when present.
It syncs missing FR coverage and PRD context from `requirements.md` back into `plan.md`, `intent.md`, and `graph.md`, mirrors any shared task skills into `.ralph/skills/`, validates the bootstrapped schema before planning, then runs full FR coverage and PRD-alignment validation after planning. After evaluator refresh, it syncs derived run-state metrics back into `run-state.md`, generates `current-task.md` so the first execution brief is already present after init, and writes `init_start` / `init_stage` / `init_end` events into `progress.txt`.

## What Claude should update each loop

Claude should update:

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

## Default loop behavior

Each loop starts from fresh context and should:

1. reread the Ralph state
2. inspect the graph first
3. choose one tiny next task
4. implement it
5. verify it
6. update the contract, plan, graph, and run-state

Claude should prefer `size=1` stories and only allow `size=2` when the work cannot be split cleanly.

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

Each story in `plan.md` should include a `test_plan=` field, and Claude should treat that as part of the one-story execution brief from `current-task.md`. A story is not complete just because unchanged repo-wide checks still pass.
Prefer targeted verification that proves the current story. Broad build or browser sweeps are still appropriate for shared infrastructure changes or milestone loops, but they should not be the default on every tiny story.

## Completion

Ralph is complete only when:

- the contract floor is satisfied
- commitment tasks are complete
- opportunity pressure is not above the divergence threshold
- remaining graph value is below the configured threshold
- the stability window is satisfied
