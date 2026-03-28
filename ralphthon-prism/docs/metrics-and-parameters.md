# Metrics And Parameters

This document explains Ralph's scoring system — what each number means, where it comes from, and what mathematical guarantees the system provides.

## Scoring Overview

Ralph decides what to build next using a pipeline of five computed values:

```
User sets:          relevance, impact, confidence, expected_value
                              ↓
Evaluator computes: score = w_r × relevance + w_i × impact
                              ↓
                    value = max(expected_value, score) × confidence
                              ↓
                    threshold = noise_floor + swing × (1 - utility)
                              ↓
Decision:           if value > threshold → explore, else → commit
```

Every number in this pipeline is either set by the user/agent, derived from project configuration, or computed from established mathematical operations. Nothing is arbitrary.

## Opportunity Scoring

### The Two Dimensions

Each opportunity is scored on two dimensions:

| Dimension | Question it answers | Range |
|-----------|-------------------|-------|
| **relevance** | "Does this serve the Building Toward goal?" | 0.0 – 1.0 |
| **impact** | "How much would the product improve if built?" | 0.0 – 1.0 |

These are set by the agent during graph updates, or seeded during init from PRD analysis.

**Why two dimensions, not four?** The previous system used novelty, relevance, leverage, and endorsement. In practice, novelty/leverage/endorsement were all measuring aspects of the same thing: "how much does this matter?" They added scoring noise without adding signal. Impact captures all three: is it novel enough to matter, does it have leverage, would users want it?

### Opportunity Score (Convex Combination)

Formula:

```
score = w_r × relevance + w_i × impact
```

Where weights sum to 1.0 (`w_r + w_i = 1.0`), making this a convex combination.

**Mathematical properties:**
- Range: [0, 1] — a convex combination of [0,1] inputs stays in [0,1]
- Monotone: increasing either input increases the score
- Bounded by inputs: score is always between min(relevance, impact) and max(relevance, impact)

### Dynamic Weights

Weights shift with project stage (contract utility):

```
w_relevance = 0.4 + 0.2 × utility
w_impact    = 0.6 - 0.2 × utility
```

| Stage | Utility | w_relevance | w_impact | Rationale |
|-------|---------|-------------|----------|-----------|
| Early | 0.0 | 0.40 | 0.60 | Exploring is valuable — cast a wider net |
| Mid | 0.5 | 0.50 | 0.50 | Balanced |
| Late | 1.0 | 0.60 | 0.40 | Stay focused on the goal |

**Properties:**
- Weights always sum to 1.0 (partition of unity)
- Neither weight drops below 0.4 or exceeds 0.6 — the 0.2 swing is bounded by two failure modes: too small (0.1) and the shift is cosmetic; too large (0.3) and early projects starve relevance while late projects starve impact. At 0.2, the shift meaningfully changes which opportunities clear the threshold without starving either dimension.
- Monotone: relevance weight strictly increases with utility

### Confidence

Confidence represents how much evidence supports the opportunity's scores.

Three levels (equally-spaced terciles of [0, 1]):

| Level | Value | Meaning |
|-------|-------|---------|
| **low** | 0.3 | Noticed something, not validated |
| **medium** | 0.6 | Adjacent evidence supports it |
| **high** | 0.9 | Direct implementation evidence |

You can also use any float in [0, 1] for precision. Confidence = 0 means "no evidence at all" and gates all value to zero.

### Opportunity Value (Expected Utility)

Formula:

```
value = max(expected_value, score) × confidence
```

This is an **expected utility** calculation from decision theory: `E[U] = P(real) × U`.

**Why `max()` instead of average?** This is **optimistic aggregation** — we take the higher of two independent estimates. This is the correct choice when error costs are asymmetric:
- Missing a good opportunity = product is permanently worse (high cost)
- Exploring a bad opportunity = one wasted iteration (low cost)

When missing things costs more than trying things, decision theory prescribes the optimistic estimator. The confidence multiplier then corrects for uncertainty.

**Properties:**
- Range: [0, 1]
- Monotone in every input (increasing any input never decreases value)
- Zero confidence gates all value to zero (no evidence → no value)
- Idempotent: evaluating the same state twice produces the same value

### Expected Value

`expected_value` is the agent's direct estimate of worth, set in `graph.md`. It competes with the dimensional score — whichever is higher is used. If not explicitly set, it defaults to 0.0 and the dimensional score takes over.

## Divergence Threshold

The threshold is the minimum opportunity value required to justify exploring instead of committing.

### Formula

```
threshold(u) = noise_floor + alignment_swing × (1 - u)
```

Where `u` = contract utility (how complete the floor is).

### Derivation from Configuration

Both parameters are derived from existing project config — they are not magic numbers:

```
noise_floor = remaining_graph_value_threshold / 2
commitment_fraction = commitment_budget / (commitment_budget + exploration_budget)
alignment_swing = remaining_graph_value_threshold × commitment_fraction
```

**noise_floor:** An individual opportunity below half the "graph is quiet" level is indistinguishable from noise. This is the minimum bar even when there's nothing else to do.

**alignment_swing:** The additional threshold when the floor still needs work. Proportional to how much of the total budget is commitment work — more commitment stories means each detour is proportionally more costly, so the bar for exploration is higher. More exploration budget → lower commitment fraction → lower swing → easier to explore.

### Example with Defaults

| Parameter | Default | Source |
|-----------|---------|--------|
| remaining_graph_value_threshold | 0.15 | intent.md |
| commitment_budget | 10 | intent.md |
| exploration_budget | 2 | intent.md |

Derived:
- noise_floor = 0.15 / 2 = 0.075
- commitment_fraction = 10 / 12 ≈ 0.833
- alignment_swing = 0.15 × 0.833 ≈ 0.125

| Utility | Threshold | Meaning |
|---------|-----------|---------|
| 0.0 | 0.200 | Project just started — high bar, focus on floor |
| 0.5 | 0.138 | Halfway — bar is lowering |
| 1.0 | 0.075 | Floor complete — low bar, free to explore |

### Override

If you explicitly set `Divergence base` and `Divergence alignment factor` in `intent.md`, those values are used instead of the derived ones. This lets you tune the exploration sensitivity per-project.

**Properties:**
- Monotonically decreasing in utility (as floor is built, bar drops)
- Range: [noise_floor, noise_floor + alignment_swing]
- Scales proportionally with graph threshold config
- More exploration budget → lower max threshold

## Contract Utility

Formula:

```
utility = Σ(weight_i × score_i) / Σ(weight_i)
```

This is a standard **weighted arithmetic mean**.

**Properties:**
- Range: [0, 1]
- Monotone: increasing any criterion score increases utility
- Normalized: utility = 1.0 only when ALL scores = 1.0

Scoring discipline:
- Use at least 4 required criteria
- Increment by +0.2 when a story partially advances a criterion
- Set 1.0 when all stories covering a criterion are done and verified — do not leave it at 0.8 out of caution, as this blocks the done gate

## Discovery Debt

Formula:

```
debt = signal_load × remaining_graph_value_threshold
```

Where:

```
signal_load = min(1.0, unscored_signals / signal_capacity)
signal_capacity = graph_max_nodes / 2
unscored_signals = observations + constraints + pending_exploration_tasks
```

**What it is:** Synthetic pressure from unprocessed graph information. When the graph contains observations/constraints that haven't been evaluated into scored opportunities, this estimates the expected value of that unprocessed information.

**Properties:**
- Returns 0 when scored opportunities already exist
- Bounded by remaining_graph_value_threshold (can't exceed "graph quiet" level)
- Proportional to signal count (more unscored signals → more potential value)
- Scales with configuration (larger graph → lower load per signal)

## Opportunity Pressure

Formula:

```
pressure = max(top_opportunity_value, discovery_debt)
```

The strongest signal from the graph — either a real scored opportunity or synthetic debt from unprocessed information.

## Done Logic

Ralph is done only when ALL conditions hold simultaneously (conjunction):

1. `contract_utility >= contract_threshold` (floor is built)
2. All commitment tasks are complete
3. `opportunity_pressure <= divergence_threshold` (no high-value opportunity waiting)
4. `remaining_graph_value <= remaining_graph_value_threshold` (graph is quiet)
5. Stable state has held for `stable_iterations_required` consecutive loops

## Configurable Parameters

All set in `intent.md` under `## Thresholds` and `## Budget`:

| Parameter | Default | Controls |
|-----------|---------|----------|
| Contract threshold | 0.9 | Minimum utility to consider the floor built |
| Remaining graph value threshold | 0.15 | Below this, the graph is "quiet" |
| Commitment budget | 10 | Planning budget for floor work |
| Exploration budget | 2 | Max promoted exploration slots |
| Stable iterations required | 3 | Consecutive quiet loops before done |
| Graph max nodes | 20 | Hard cap on graph size |
| Graph max edges | 30 | Hard cap on edge count |
| Active opportunity cap | 5 | Max active opportunities |
| Story max size | 2 | Max story size (prefer 1) |
| Divergence base | (derived) | Override noise floor |
| Divergence alignment factor | (derived) | Override alignment swing |

## Where Values Come From

| File | Owns | Set by |
|------|------|--------|
| `intent.md` | Criteria weights/scores, budgets, thresholds | Init + agent each iteration |
| `plan.md` | Task priorities, sizes, pool shape | Init + agent each iteration |
| `graph.md` | Opportunity scores (relevance, impact, confidence, EV) | Init seeds + agent discovers |
| `run-state.md` | Iteration snapshot, verification results, booleans | Agent writes, evaluator syncs |
| `evaluator.md` | All derived metrics (utility, threshold, pressure, recommendation) | Computed before each iteration |

## Mathematical Guarantees

These properties are verified by automated tests across the full input range:

1. **All outputs bounded [0, 1]** — no value ever escapes the valid range
2. **Monotonicity** — better inputs always produce equal or better outputs
3. **Weights sum to 1.0** — at every project stage
4. **Zero confidence = zero value** — regardless of other inputs
5. **Score bounded by inputs** — can't extrapolate beyond min/max of dimensions
6. **Threshold monotone decreasing** — easier to explore as floor is built
7. **Threshold scales with config** — larger graph threshold → proportionally larger range
8. **More exploration budget → lower threshold** — configuration intent is respected
9. **Exploration only above threshold** — never recommended when value < threshold
10. **Done requires all conditions** — no single condition can override others
