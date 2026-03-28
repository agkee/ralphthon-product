# Ralph: Comprehensive Analysis

## What It Is

**Ralph** is a divergent harness for autonomous coding agents (Claude Code / OpenAI Codex). It wraps agent execution with a continuous knowledge graph, live evaluator, and spec-grounded divergence mechanism. The core thesis: **the initial PRD is rarely the optimal solution** — Ralph discovers emergent opportunities during implementation while keeping the original spec as the minimum deliverable floor.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                        USER PROJECT                         │
│                     (PRD.md + codebase)                     │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                     RALPH HARNESS                           │
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │  Init Phase  │→ │  Loop Phase  │→ │ Completion Phase │  │
│  │ (intent +    │  │ (N iters)    │  │ (report)         │  │
│  │  planning)   │  │              │  │                  │  │
│  └──────────────┘  └──────┬───────┘  └──────────────────┘  │
│                           │                                 │
│         ┌─────────────────┼─────────────────┐               │
│         ▼                 ▼                 ▼               │
│  ┌────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ Evaluator  │  │  Knowledge   │  │  Validation  │        │
│  │ (scoring,  │  │   Graph      │  │  & Repair    │        │
│  │  metrics)  │  │ (20 nodes,   │  │  (preflight, │        │
│  │            │  │  30 edges)   │  │   schema)    │        │
│  └────────────┘  └──────────────┘  └──────────────┘        │
│                                                             │
│  ┌────────────┐  ┌──────────────┐  ┌──────────────┐        │
│  │ Skill      │  │  Dashboard   │  │  Progress    │        │
│  │ Router     │  │  (Web UI)    │  │  Tracker     │        │
│  └────────────┘  └──────────────┘  └──────────────┘        │
└─────────────────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                  .ralph/ STATE FILES                         │
│  intent.md │ plan.md │ graph.md │ run-state.md │ evaluator.md│
│  requirements.md │ environment.md │ current-task.md          │
│  progress.txt │ skills/ │ initial-snapshot.md                │
└─────────────────────────────────────────────────────────────┘
```

---

## Main Execution Flow

```
                    ┌──────────────┐
                    │  User has a  │
                    │  project +   │
                    │  PRD.md      │
                    └──────┬───────┘
                           │
                           ▼
              ┌────────────────────────┐
              │   init-intent.sh       │
              │  ┌──────────────────┐  │
              │  │ Parse PRD → FRs  │  │
              │  │ Scan env vars    │  │
              │  │ Infer "Building  │  │
              │  │  Toward" goal    │  │
              │  │ User selects     │  │
              │  └──────────────────┘  │
              └────────────┬───────────┘
                           │
                           ▼
              ┌────────────────────────┐
              │   init-plan.sh         │
              │  ┌──────────────────┐  │
              │  │ Create task pool │  │
              │  │ Seed graph       │  │
              │  │ Set criteria +   │  │
              │  │  weights         │  │
              │  └──────────────────┘  │
              └────────────┬───────────┘
                           │
                           ▼
              ┌────────────────────────┐
              │   loop.sh (N iters)    │◄─────────────────┐
              │                        │                  │
              │  1. Load all state     │                  │
              │  2. Preflight validate │                  │
              │  3. Repair if needed   │                  │
              │  4. Compact graph      │                  │
              │  5. Evaluate metrics   │                  │
              │  6. Select next task   │                  │
              │  7. Generate brief     │                  │
              │  8. Agent executes     │                  │
              │  9. Update state       │                  │
              │ 10. Check done gates   │                  │
              └────────────┬───────────┘                  │
                           │                              │
                     ┌─────┴─────┐                        │
                     │  Done?    │── No ──────────────────┘
                     └─────┬─────┘
                           │ Yes
                           ▼
              ┌────────────────────────┐
              │  Completion Report     │
              │  Initial vs Delivered  │
              │  FR coverage analysis  │
              │  Divergence value      │
              └────────────────────────┘
```

---

## The Mathematical Core

Every number in Ralph's scoring pipeline traces to either project configuration, an established mathematical operation, or an agent-set input with a defined rubric. Nothing is arbitrary.

### Scoring Pipeline

```
Agent sets:       relevance (0–1), impact (0–1), confidence (low/med/high), expected_value (0–1)
                              │
Evaluator computes:           ▼
                  score = w_r × relevance + w_i × impact     ← convex combination
                              │
                              ▼
                  value = max(EV, score) × confidence         ← expected utility
                              │
                              ▼
                  threshold = noise_floor + swing × (1 - u)   ← derived from config
                              │
                              ▼
                  value > threshold → explore                  ← decision rule
```

### Divergence Threshold

The threshold is the minimum opportunity value that justifies exploring instead of committing. Both parameters are derived from project configuration:

```
noise_floor = remaining_graph_value_threshold / 2
commitment_fraction = commitment_budget / (commitment_budget + exploration_budget)
alignment_swing = remaining_graph_value_threshold × commitment_fraction
threshold(u) = noise_floor + alignment_swing × (1 - u)
```

With defaults (commitment=10, exploration=2, graph_threshold=0.15):

```
    Threshold
    0.15 ┤ ╲
         │   ╲
    0.10 ┤     ╲────────
         │
    0.05 ┤
         │
    0.00 ┼─────────────────
         0.0  0.3  0.6  0.9
            Contract Utility
```

**Properties:**
- Monotonically decreasing — easier to explore as floor is built
- noise_floor derived from graph threshold (not hardcoded)
- alignment_swing scales with exploration budget ratio
- Higher exploration budget → lower threshold → more willing to explore

### Opportunity Scoring

```
score(o) = w_relevance × relevance + w_impact × impact
```

**Dynamic weights** shift with project stage:

| Stage | Utility | w_relevance | w_impact | Rationale |
|-------|---------|-------------|----------|-----------|
| Early | 0.0 | 0.40 | 0.60 | Cast wider net — impact matters more |
| Mid | 0.5 | 0.50 | 0.50 | Balanced |
| Late | 1.0 | 0.60 | 0.40 | Stay focused — relevance matters more |

**Mathematical properties:**
- Weights sum to 1.0 (partition of unity — convex combination)
- Both weights ∈ [0.4, 0.6] (neither dimension ever ignored)
- Score bounded by min/max of inputs (can't extrapolate)
- Monotone in both dimensions

### Confidence

Three evidence-based levels (equally-spaced terciles):

| Level | Value | When to use |
|-------|-------|-------------|
| low | 0.3 | Noticed something, not validated |
| medium | 0.6 | Adjacent evidence supports it |
| high | 0.9 | Direct implementation evidence |

Or any explicit float in [0, 1]. Confidence = 0 gates all value to zero.

### Opportunity Value (Expected Utility)

```
value = max(expected_value, score) × confidence
```

Uses **optimistic aggregation** (`max`) because error costs are asymmetric:
- Missing a good opportunity = product is permanently worse (high cost)
- Exploring a bad opportunity = one wasted iteration (low cost)

Decision theory prescribes the optimistic estimator when false negatives cost more than false positives. The confidence multiplier then corrects for uncertainty.

### Contract Utility

```
utility = Σ(weight_i × score_i) / Σ(weight_i)
```

Standard weighted arithmetic mean. Range [0, 1], monotone in each score.

---

## Knowledge Graph (Bio-Inspired Memory)

```
┌─────────────────────────────────────────────────┐
│                KNOWLEDGE GRAPH                   │
│              (max 20 nodes, 30 edges)            │
│                                                  │
│  ┌──────────┐    ┌──────────────┐               │
│  │  Goals    │───▶│ Observations │               │
│  │  (min 1)  │    │              │               │
│  └──────────┘    └──────┬───────┘               │
│       │                 │                        │
│       ▼                 ▼                        │
│  ┌──────────┐    ┌──────────────┐               │
│  │Constraints│   │   Active     │               │
│  │  (min 1)  │   │ Opportunities│               │
│  └──────────┘    │  (max 5)     │               │
│                  └──────┬───────┘               │
│                         │                        │
│         ┌───────────────┼───────────────┐        │
│         ▼ score < cap   ▼ promoted      ▼ expired│
│  ┌────────────┐  ┌──────────┐  ┌──────────────┐ │
│  │  Dormant   │  │ Promoted │  │   Lessons    │ │
│  │   Pool     │  │ → explore│  │  (CRISPR)    │ │
│  │  (Hsp90)   │  │   tasks  │  │  budget=5    │ │
│  │   cap=10   │  └──────────┘  │  TTL by      │ │
│  │  cooldown  │                │  severity    │ │
│  │  =3 loops  │                └──────────────┘ │
│  └────────────┘                                  │
└─────────────────────────────────────────────────┘
```

- **Dormant Pool (Hsp90)**: Pruned opportunities stored for potential resurfacing after cooldown (3 loops). Re-evaluated if utility shifts by >0.03.
- **Lessons (CRISPR)**: Budget of 5 lessons with TTL by severity (high=12, medium=6, low=3 loops). Oldest low-severity dropped first.

---

## State File System

All state is **plain Markdown** — human-readable, diff-able, git-friendly.

```
.ralph/
├── intent.md              # Contract: criteria, weights, scores, "Building Toward"
├── plan.md                # Task pools: commitment (floor) + exploration (divergence)
├── graph.md               # Knowledge graph: goals, constraints, observations, opportunities
├── run-state.md           # Live snapshot: iteration, metrics, decisions, verification
├── evaluator.md           # Generated: contract utility, threshold, done blockers
├── requirements.md        # Parsed PRD: FR-* entries, goals, non-goals
├── environment.md         # Env vars: available, required, missing (no secrets)
├── current-task.md        # Generated execution brief for agent
├── initial-snapshot.md    # Captured at init for final comparison
├── completion-report.md   # Generated at end: initial vs delivered
├── progress.txt           # Append-only event log with timestamps
└── skills/                # Mirrored vendor skill files
```

---

## Task Selection Logic

```
                    ┌─────────────────┐
                    │ Pending Tasks   │
                    └────────┬────────┘
                             │
                    ┌────────┴────────┐
                    ▼                 ▼
           ┌──────────────┐  ┌──────────────┐
           │  Commitment  │  │  Exploration │
           │  (from spec) │  │  (from graph)│
           │ sort by      │  │ linked opp   │
           │ priority,    │  │ value >      │
           │ size, id     │  │ threshold?   │
           └──────┬───────┘  └──────┬───────┘
                  │                  │
                  └────────┬─────────┘
                           ▼
                  ┌──────────────────┐
                  │ Compare:         │
                  │ explore.priority │
                  │ < commit.priority│
                  │   OR             │
                  │ equal AND value  │
                  │ > threshold      │
                  └────────┬─────────┘
                           │
                    ┌──────┴──────┐
                    ▼             ▼
              Exploration    Commitment
              (diverge)      (converge)
```

---

## Done Gate (5-Condition Check)

All conditions must be true simultaneously for 3 consecutive loops:

```
┌─────────────────────────────────────────────────┐
│                DONE CONDITIONS                   │
│                                                  │
│  ☐ Contract utility ≥ threshold (default 0.9)   │
│  ☐ All commitment tasks complete                │
│  ☐ Opportunity pressure ≤ divergence threshold  │
│  ☐ Remaining graph value ≤ graph threshold      │
│  ☐ Stable for ≥ 3 consecutive loops             │
│  ☐ No missing environment variables             │
│                                                  │
│  ALL TRUE → COMPLETE                            │
│  ANY FALSE → CONTINUE LOOP                      │
└─────────────────────────────────────────────────┘
```

---

## Module Map

| Module | Responsibility |
|--------|----------------|
| `harness.py` | Scoring formulas: opportunity value, divergence threshold, confidence |
| `evaluator.py` | Live metrics engine: contract utility, pressure, task selection, done blockers |
| `graph_compactor.py` | Graph pruning, dormant pool, lessons, budget allocation |
| `state_validator.py` | Schema validation, cross-validation (FR coverage, caps, done logic) |
| `state_repair.py` | Automatic recovery: normalize sections, fill defaults, fix placeholders |
| `validation_gate.py` | Pre-loop reconciliation: repair → sync → compact → evaluate → render |
| `requirements_inventory.py` | PRD parsing: extract FR-* entries, goals, UX, NFRs |
| `env_inventory.py` | Scan `.env*` files + codebase for env var references |
| `skill_router.py` | Task-to-skill routing via explicit `skill=` field |
| `task_context.py` | Generate minimal execution brief for agent |
| `completion_report.py` | Initial vs delivered comparison report |
| `dashboard.py` | Web UI backend (HTTP server on :8000) |
| `models.py` | Data classes: Criterion, IntentContract, Budget, Thresholds, ScoringWeights |
| `progress_tracker.py` | Parse append-only event log |
| `interruption_recovery.py` | Detect + recover from crashed loops |

---

## Key Parameters

| Parameter | Default | Effect |
|-----------|---------|--------|
| Contract threshold | 0.9 | Floor must reach 90% before considering done |
| Remaining graph value threshold | 0.15 | Below this, graph is "quiet" |
| Divergence base | (derived) | Noise floor = graph_threshold / 2 |
| Divergence alignment factor | (derived) | Swing scales with exploration budget ratio |
| Commitment budget | 10 | Planning budget for baseline work |
| Exploration budget | 2 | Max promoted exploration slots |
| Stable loops required | 3 | Quiet iterations before declaring done |
| Graph max nodes | 20 | Hard cap, pruned intelligently |
| Graph max edges | 30 | Hard cap |
| Active opportunity cap | 5 | Max concurrent opportunities |
| Dormant pool cap | 10 | Pruned-but-preserved opportunities |
| Dormant cooldown | 3 loops | Before re-evaluation eligible |
| Lesson budget | 5 | Max concurrent learnings |
| Story max size | 2 | Keep stories small for frequent re-evaluation |

---

## Mathematical Guarantees

These properties are verified by automated tests across the full input range:

1. **All outputs bounded [0, 1]** — contract utility, opportunity value, scores
2. **Monotonicity** — better inputs always produce equal or better outputs
3. **Weights sum to 1.0** — at every project stage (partition of unity)
4. **Zero confidence = zero value** — no evidence means no action
5. **Score bounded by inputs** — convex combination can't extrapolate
6. **Threshold monotone decreasing** — easier to explore as floor is built
7. **Threshold scales with config** — derived from budget + graph threshold, not hardcoded
8. **More exploration budget → lower threshold** — configuration intent is respected
9. **Exploration only above threshold** — never recommended when value < threshold
10. **Done requires all conditions** — conjunction, no single condition overrides

---

## Design Principles

1. **Floor is sacred** — PRD requirements are the minimum, never traded away
2. **Small loops win** — Size=1 stories preferred for frequent re-evaluation
3. **Graph stays usable** — 20-node cap with intelligent pruning, not deletion
4. **Exploration earns its place** — Must justify through graph + math
5. **Live math drives control** — Evaluator is the single source of truth
6. **Fresh context every loop** — Agent gets only what's needed for one story
7. **State stays small** — 6 core files, everything else generated

---

## "Building Toward" — The Secret Weapon

During init, the user answers: *"What are you really achieving?"* — not "what does the product do" but the strategic outcome.

- **Example**: "Maximize paid conversion by proving personal context makes AI unmistakably better than generic AI"
- **Analysis**: Strategic reasoning about why specific moments matter
- **Open Questions**: 5-8 strategic uncertainties the PRD doesn't answer

Every loop, the agent evaluates discoveries against the strategic Analysis and Open Questions. All exploration stories must include `serves_building_toward=` explaining their connection. This makes divergence **purposeful, not random**.

---

## Summary

Ralph is a **continuous discovery harness** that turns autonomous coding agents from simple task-executors into strategic builders. It protects the spec floor through contract thresholds, surfaces hidden opportunities through a bounded knowledge graph, controls exploration via a mathematically derived divergence threshold that tightens as the floor is built, and declares completion only when the frontier is genuinely exhausted across 3 stable iterations. The entire system runs on plain Markdown state files, zero external dependencies, with 10 formally verified mathematical guarantees.
