# Dashboard

Ralph ships with a lightweight monitoring dashboard.

Run it with:

```bash
./ralph-dashboard.sh /path/to/project
```

The dashboard serves a local UI and reads the live Ralph state from the target project.

## What it shows

The default dashboard is intentionally small. It focuses on the operator questions Ralph needs to answer right now:

- what loop are we on
- how much of the floor is satisfied
- is there still meaningful discovery pressure
- what is the current story
- what happened most recently
- why is Ralph not done yet

The dashboard has three columns:

**Left — What Ralph is Building**
- Story list with status (done/building now/next #N)
- Active story name and remaining count in subtitle
- Click any completed story to see the graph snapshot from that iteration

**Center — What Ralph Learned**
- Knowledge graph with observation and opportunity nodes
- Opportunity nodes show value number, confidence ring, and relevance/impact bars inline
- Observation nodes show notes snippet directly on the node
- Click story rows on the left to time-travel the graph to that iteration

**Right — Live Scoring + Done Conditions**
- Contract utility with progress bar and threshold marker
- Explore gate: opportunity pressure vs threshold (EXPLORING/COMMITTED badge)
- Top opportunity with value and confidence
- Remaining graph value with progress bar
- Scoring weights split (relevance vs impact, shifts with stage)
- Each metric card has a hover tooltip explaining what it means
- Done condition checklist with pass/fail indicators

Additional data (environment readiness, PRD inputs, FR coverage, task pool, opportunity frontier) is available via the `/api/state` JSON endpoint for programmatic use.

## Sources of truth

The dashboard is intentionally split:

- derived control values come from a fresh evaluator pass on every request
- narrative context comes from `run-state.md`, `graph.md`, `plan.md`, `environment.md`, and `progress.txt`
- when raw state and live evaluator values differ, the dashboard surfaces a warning instead of silently mixing them

Each major section includes a visible source label in the UI.

Loop timing and stage updates are parsed from structured `loop_start`, `loop_stage`, and `loop_end` events in `progress.txt`.
Those stage updates now include per-phase durations, so the dashboard can show where a slow loop actually spent its time.

Init and loop wrappers now sync derived run-state fields from the live evaluator after refresh, so the dashboard should usually match `run-state.md`. If warnings still appear, Ralph is signaling real state drift worth fixing rather than expected staleness.

## Metric formulas

The dashboard includes hover help for the main metrics:

- `Cₜ = Σ(αᵢ · sᵢ) / Σαᵢ`
- `value(o) = max(EV(o), score(o)) × confidence(o)`
- `Opportunity pressure = max(max(value(o)), discovery_debt)`
- `Remaining graph value = Σ value(o) + discovery_debt`

If the graph frontier is empty but Ralph still sees unresolved discovery work, the dashboard shows that extra pressure as `discovery debt` so the project does not look artificially quiet.

That `discovery debt` term is recomputed from the current graph and task pool on every refresh. It is not meant to stay at a single fixed value unless the unresolved graph state is itself unchanged.

If the graph has active opportunities but they are still all zero-valued, the dashboard treats that as an under-scored frontier. Ralph will keep pressure above zero and show the best active opportunity ID until that frontier is either scored honestly or retired.

Confidence is explicit: the agent sets it as a numeric value (0.3/0.6/0.9) based on evidence strength. The dashboard shows the value directly on each opportunity node along with relevance/impact bars.

The Live Scoring panel on the right shows the key metrics: contract utility progress, the explore gate (opportunity pressure vs threshold), top opportunity details, remaining graph value, and current scoring weights. Each card has a tooltip explaining what it means in plain English.

## Done condition

Ralph only reports `Done` when all five gates pass:

1. contract utility meets the contract threshold
2. commitment tasks are complete
3. opportunity pressure is below the live divergence threshold
4. remaining graph value is below the residual graph threshold
5. stable loops has reached the configured requirement

The dashboard now shows each of these checks as pass/fail with the live numbers Ralph is comparing.

## Refresh behavior

Auto refresh is off by default. You can:

- click `Refresh`
- or enable `Auto refresh`

The UI always fetches live state from the current project path instead of caching old derived values.
