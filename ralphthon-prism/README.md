# Ralph

Current agentic workflows are entirely convergent. They assume the human's initial PRD is the ceiling and optimize for faithful execution. Ralph proves the initial plan is rarely the optimal solution.

Ralph is a divergent harness for autonomous coding agents. It wraps Claude Code or OpenAI Codex with a continuous knowledge graph and a live evaluator. As the agent builds, every iteration surfaces emergent ideas and opportunities that only materialize once you actually start writing code. The system scores these discoveries against the user's core goals. Ideas that clear a confidence threshold get added to the graph. When the graph detects enough unaddressed value, the evaluator triggers new stories that expand the original spec.

The initial PRD acts strictly as the floor. The harness can only diverge upward.

Execution ends when two things are true: every story in the original spec passes, and the expected value of the remaining knowledge graph drops below a strict utility threshold. Ralph is only truly done when it has systematically exhausted every high-value opportunity and there is nothing left in the unknown unknowns worth building.

## How it works

1. **You give Ralph a PRD and a goal.** Ralph reads your spec, then asks: "Your spec is the floor. When Ralph finds a way to go further, what should it chase?" Your answer steers all divergence.

2. **Ralph plans from your spec.** It extracts requirements, builds a task pool of small stories (size 1-2), seeds a compact knowledge graph, and creates a weighted contract against your goals.

3. **Ralph builds one story per loop.** Each iteration: read state with fresh context, pick the highest-value next step, implement it, verify it, update the contract scores, evaluate what was learned against the strategic goal, update the knowledge graph.

4. **Discoveries happen while building.** The graph captures observations, constraints, and opportunities that only become visible during implementation. When an opportunity scores above the divergence threshold, Ralph pauses planned work to explore it -- then resumes. The floor still gets built; Ralph takes a detour when it finds something genuinely worth doing.

5. **Ralph stops when the graph is quiet.** All planned stories pass. No high-value opportunity remains. The graph has been stable for 3 consecutive loops. Only then is Ralph done.

```mermaid
flowchart TD
    A["Your project + PRD"] --> C["Ralph init"]
    C --> S

    subgraph S["Ralph state (.ralph/)"]
        D["intent.md"]
        E["plan.md"]
        H["graph.md"]
        I["run-state.md"]
        T["evaluator.md"]
    end

    S --> J["Fresh-context loop"]
    J --> V["Reconcile + validate"]
    V --> K["Select next story"]
    K --> L["Implement + verify"]
    L --> M["Update state + graph"]
    M --> S
    T --> O{"Done?"}
    O -- "Floor met, graph quiet,\nstable for 3 loops" --> P["Complete"]
    O -- "Stories remain or\ngraph has value" --> J

    classDef input fill:#f4f1ea,stroke:#9a7b4f,color:#2e2418,stroke-width:1.5px;
    classDef state fill:#eef6ff,stroke:#3b82f6,color:#0f172a,stroke-width:1.5px;
    classDef loop fill:#f3fff4,stroke:#22c55e,color:#052e16,stroke-width:1.5px;
    classDef decision fill:#fff7ed,stroke:#f97316,color:#431407,stroke-width:1.5px;

    class A,C input;
    class D,E,H,I,T state;
    class J,V,K,L,M loop;
    class O,P decision;
```

## Quick start

```bash
# Initialize -- Ralph reads your PRD, you pick a strategic goal, it plans
./workflows/claude/init-intent.sh /path/to/project

# Run 10 iterations
./workflows/claude/loop.sh 10 /path/to/project

# Watch it work
./ralph-dashboard.sh /path/to/project
```

Works the same with Codex:

```bash
./workflows/codex/init-intent.sh /path/to/project
./workflows/codex/loop.sh 10 /path/to/project
```

If your project needs secrets, create `/path/to/project/.env.ralph`. Ralph loads `.env.ralph`, then `.env.local`, then `.env`.

## The knowledge graph

The graph is how Ralph discovers what your spec didn't know to ask for. It's compact on purpose -- goals, constraints, observations, active opportunities, promoted opportunities, and edges connecting them. Capped at 20 nodes and 30 edges.

As Ralph builds, it evaluates every iteration from three perspectives:

- **Engineering**: what did I learn about the implementation?
- **Product**: what would feel incomplete or mechanical to a real user?
- **Strategic**: what is the product NOT doing that the goal needs?

Observations that surface meaningful upside become scored opportunities. Opportunities that clear the divergence threshold become exploration stories. Pruned opportunities don't get destroyed -- they move to a dormant pool and can resurface when the project context changes.

## The divergence gate

Ralph doesn't explore randomly. A mathematical gate controls when divergence happens:

```
divergence_threshold = base + alignment_factor * (1 - contract_utility)
```

Early on (low utility), the threshold is loose -- exploration is easier. As the floor gets built (utility rises), the threshold tightens -- only genuinely high-value opportunities can interrupt planned work. This is how Ralph balances "build the spec" with "discover something better."

An opportunity's value is `max(expected_value, score) × confidence`, where score is a weighted sum of relevance and impact with dynamic weights that shift by project stage (early: impact-heavy for broader exploration; late: relevance-heavy to stay focused). See `docs/metrics-and-parameters.md` for the full scoring reference.

## When is Ralph done?

Five conditions must all be true:

1. **Contract utility >= threshold** (default 0.9) -- your requirements are met
2. **All commitment stories complete** -- every planned task is done
3. **Opportunity pressure <= divergence threshold** -- no discovery worth exploring remains
4. **Remaining graph value <= threshold** (default 0.15) -- nothing left worth building
5. **Stable for 3 consecutive loops** -- confirmed quiet, not a temporary lull

At completion, Ralph generates a report comparing initial requirements to delivered outcomes: which FRs were covered, what was built beyond the spec, and how scope changed.

## Building Toward

When you start Ralph, it reads your PRD and asks what you're really after. This isn't re-asking what to build -- your spec already answers that. It's asking: when Ralph finds something your spec didn't cover, what should it measure that against?

The answer becomes the "Building Toward" statement. Every iteration, Ralph evaluates discoveries against this statement, the strategic analysis, and open questions derived from it. Exploration stories must include `serves_building_toward=` explaining the connection. This is how divergence stays purposeful instead of random.

## State files

Ralph keeps all state in `.ralph/`:

| File | Purpose |
|------|---------|
| `intent.md` | The user contract -- weighted criteria, scores, Building Toward statement, thresholds |
| `plan.md` | Task pool -- commitment stories (from spec) and exploration stories (from graph) |
| `graph.md` | Knowledge graph -- goals, constraints, observations, opportunities, edges |
| `run-state.md` | Live execution snapshot -- current iteration, selected story, metrics, verification |
| `evaluator.md` | Generated control report -- derived metrics, next-step recommendation, done blockers |
| `environment.md` | Environment inventory -- available, required, and missing variables |
| `requirements.md` | Generated planning digest of PRD -- product goals, FRs, non-goals, UX notes |
| `current-task.md` | Generated execution brief for the current story -- live metrics, skill file, context |
| `skills/` | Mirrored skill files (e.g. taste-skill for design stories) |
| `initial-snapshot.md` | Captured at init for comparison at completion |
| `completion-report.md` | Generated at completion -- initial vs delivered requirements |

Plus `progress.txt` -- an append-only log of all init and loop events with timestamps and durations.

See [metrics-and-parameters.md](docs/metrics-and-parameters.md) for all default thresholds, budgets, and caps.

## Runtime knobs

| Variable | Default | Purpose |
|----------|---------|---------|
| `RALPH_AGENT_TIMEOUT_SECONDS` | 1800 | Hard cap for the main agent pass per loop |
| `RALPH_RECOVERY_TIMEOUT_SECONDS` | 600 | Hard cap for the recovery pass |
| `RALPH_INTERRUPTED_LOOP_MODE` | repair | How to handle a crashed prior loop (`repair` or `reset`) |
| `RALPH_MAX_CONSECUTIVE_PREFLIGHT_FAILURES` | 3 | Stop after this many preflight failures in a row |

## Agents

Ralph works identically with Claude Code and OpenAI Codex. Both agents get the same init experience (intent selection), the same prompt (exploration policy, anti-gaming rules, Building Toward integration, strategic review, lesson learning), and the same loop features (graph snapshots, completion reports, skill preloading). The only difference is how the CLI is invoked.

## Documentation

- [Architecture](docs/architecture.md) -- system diagrams, sequence flow, done-state machine
- [Design principles](docs/design-principles.md) -- the 7 rules Ralph follows
- [Formal spec](docs/formal-spec.md) -- mathematical specification of the runtime model
- [Metrics and parameters](docs/metrics-and-parameters.md) -- all defaults and formulas
- [Planning workflow](docs/planning-workflow.md) -- how init works
- [Claude Code workflow](docs/claude-code-workflow.md) -- operator guide for Claude
- [Codex workflow](docs/codex-workflow.md) -- operator guide for Codex
- [Dashboard](docs/dashboard.md) -- monitoring UI guide
- [Failure modes](docs/failure-modes.md) -- known issues and mitigations
- [Validation checklist](docs/validation-checklist.md) -- pre-merge checks

## License

MIT
# ralphthon-prism
