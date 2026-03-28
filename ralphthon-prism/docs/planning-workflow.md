# Planning Workflow

Ralph planning is the `init` stage. It converts a repo and any existing PRD/spec into the default Ralph state.

## Inputs

Ralph planning inspects:

- the target repository
- `PRD.md` first when present anywhere in the project tree
- otherwise any PRD or spec files
- README and manifests
- tests and configs
- `.env`-style files and env references

## Outputs

After init, the target project should have:

- `.ralph/intent.md`
- `.ralph/plan.md`
- `.ralph/environment.md`
- `.ralph/requirements.md`
- `.ralph/graph.md`
- `.ralph/run-state.md`
- `.ralph/evaluator.md`
- `progress.txt`

## What each file is for

### `intent.md`

Planning should turn the project idea into a usable contract:

- what the project is
- what outcome the user wants
- what the explicit floor is
- what criteria Ralph will score over time
- use at least 4 criteria so contract utility stays honest over multiple loops
- increment scores by `+0.2` when a story partially advances a criterion; set `1.0` when all stories covering a criterion are done and verified — do not leave it at `0.8` out of caution
- init mechanically backfills the FR, UX/interface, and non-functional criteria from `requirements.md` if the planning pass omitted them

Important fields:

- `weight=`
- `current_score=`
- `Contract threshold`
- `Divergence base`
- `Divergence alignment factor`

### `plan.md`

Planning should create a small task pool, not a rigid roadmap.

Important fields:

- `priority=`
- `size=`
- `title=`
- `outcome=`
- `acceptance=`
- `source=`
- `test_plan=`
- `rationale=` for exploration tasks
- optional `kind=` and `skill=` fields for task-specific execution guidance
- `Last reprioritized iteration`

The goal is that each story can stand on its own later in the loop without losing the original PRD context.
`test_plan=` should capture the direct coverage Ralph is expected to add or update for that story, not just the repo-wide checks it might rerun afterward.

**Story ordering and divergence:** Public/shareable features (public pages, social cards, share flows) should appear no later than the 60-70% mark of the commitment pool. These features unblock the highest-value exploration opportunities. Placing them at the end starves the divergence mechanism — by the time they land, there is no iteration runway left to explore the opportunities they unlock.
For visual frontend work, tasks can carry `kind=design | skill=taste-skill` so the loop can load a shared design skill only for that story.

If `requirements.md` contains extracted `FR-*` entries, every one of them should appear in the initial commitment task pool. Large FRs should be split into multiple small commitment stories rather than dropped.

### `environment.md`

Planning should treat this as the environment-readiness source of truth.

Important fields:

- `Loaded env files`
- `source=`
- `required_by=`
- `status=available|missing`

### `requirements.md`

Planning should treat this as the canonical digest of the PRD/spec, not just an FR list.

Important fields:

- summarized product goals
- summarized non-goals
- summarized UX/interface notes
- summarized information architecture
- summarized non-functional requirements
- summarized AI system notes
- `FR-*`
- `title=`
- `summary=`
- `source=`

This file is generated so init can prove the floor is fully represented in the initial commitment task pool and so the rest of the PRD context is still available when Ralph writes `intent.md`, `plan.md`, and `graph.md`.
The FR extractor prefers `PRD.md` and supports `FR-*` entries written as headings, bullets, or numbered-list items under `## Functional Requirements`.
It also carries launch decisions, V1 scope, and core user flow forward so init can preserve fixed architecture choices and the front-door product flow.

### `graph.md`

Planning should seed a compact graph that can support later discovery.

Important fields:

- goals
- constraints
- observations
- active opportunities
- promoted opportunities

For opportunities:

- `relevance`
- `impact`
- `expected_value`
- `confidence`
- if planning introduces exploration work, the graph should contain at least one matching non-zero active opportunity

### `run-state.md`

Planning should leave Ralph in an honest pre-execution state.

Important fields:

- `Iteration`
- `Selected story`, `Top opportunity`, and `Next task` as canonical IDs only
- `Contract utility`
- `Opportunity pressure`
- `Remaining graph value`
- `Divergence threshold`
- `Stable loops`
- completion booleans

### `evaluator.md`

This is generated after planning. It should summarize:

- the live contract score
- the live graph pressure
- the next-task recommendation
- the current done blockers

### `progress.txt`

This is the plain project-level log maintained by the wrappers.
Init now writes structured progress events as it goes, including `init_start`, `init_stage`, and `init_end`, so you can see planning progress before the first loop begins.

## Planning goals

Planning should produce:

- a clear floor in `intent.md`
- a small task pool in `plan.md`
- a compact discovery graph in `graph.md`
- an honest pre-execution state in `run-state.md`
- a generated evaluator recommendation in `evaluator.md`

## Task sizing

The planning pass should default to very small stories.

- `size=1`: the preferred default
- `size=2`: the maximum allowed story size

If a task feels like a medium feature, it should be split before the loop starts.

## Graph expectations

The planning graph should be useful, but not heavy. The default graph keeps only:

- goals
- constraints
- observations
- active opportunities
- promoted opportunities
- optional edges

If nothing meaningful is known yet for a section, use `- (none)`.

## Environment readiness

`environment.md` is generated automatically. Planning should use it, not replace it with prose.

If a missing variable affects execution, Ralph should reflect that in:

- `intent.md` as missing context
- `plan.md` as setup or unblock work
- `graph.md` as a constraint or observation
- `run-state.md` as part of the current truth

## Init wrappers

Codex:

```bash
./workflows/codex/init-intent.sh /path/to/project
```

Claude Code:

```bash
./workflows/claude/init-intent.sh /path/to/project
```

Both wrappers:

- bootstrap the Ralph files if needed
- generate `environment.md`
- generate `requirements.md`
- mirror task-specific skill files into `.ralph/skills/`
- sync `requirements.md` into `intent.md`, `plan.md`, and `graph.md` so missing FR tasks and anti-goals are backfilled, existing commitment stories have their `source=` FR citations normalized when possible, fixed launch decisions are preserved in early scaffold work, landing-page scope is reflected in the initial commitment pool, and zeroed-out active opportunities are seeded with non-zero initial scores when the PRD clearly implies real upside
- validate the bootstrapped schema before planning
- run the planning agent
- run a local reconcile pass after planning that repairs schema drift, syncs requirements coverage, mirrors skills, compacts the graph, regenerates `evaluator.md`, syncs derived run-state metrics, and rewrites `current-task.md`
- fully validate only after that reconcile pass, so stale derived fields do not cause avoidable failures
