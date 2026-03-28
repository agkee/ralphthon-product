# Formal Spec

This document describes the default Ralph runtime model as implemented in the repository today.

## State

At loop step `t`, Ralph operates over:

`Sₜ = (I, Pₜ, Gₜ, Rₜ, Eₜ)`

Where:

- `I` = intent contract
- `Pₜ` = current task pool
- `Gₜ` = current compact graph
- `Rₜ` = current run-state
- `Eₜ` = environment inventory

## Contract utility

`Cₜ = Σ(αᵢ · sᵢ) / Σαᵢ`

Where:

- `αᵢ` = criterion weight
- `sᵢ` = current criterion score

Properties: range [0, 1], monotone in each `sᵢ`.

## Opportunity score

For each active opportunity `o`:

`score(o) = wᵣ(Cₜ) · R(o) + wᵢ(Cₜ) · I(o)`

Where:

- `R(o)` = relevance (how closely it serves the Building Toward goal)
- `I(o)` = impact (how much the product would improve if built)
- `wᵣ(u) = 0.4 + 0.2u` (relevance weight, increases with utility)
- `wᵢ(u) = 0.6 - 0.2u` (impact weight, decreases with utility)

Properties:
- `wᵣ + wᵢ = 1` (partition of unity, convex combination)
- `wᵣ, wᵢ ∈ [0.4, 0.6]` (neither dimension ignored)
- `score ∈ [min(R, I), max(R, I)]` (bounded by inputs)
- Monotone in both `R` and `I`

## Confidence

`conf(o) ∈ {0.3, 0.6, 0.9}` (low, medium, high) or explicit float in [0, 1].

Set by the agent based on evidence strength. No inference formula — the agent decides.

## Opportunity value

`value(o) = max(EV(o), score(o)) × conf(o)`

Where:

- `EV(o)` = explicit expected value in the graph
- `max()` = optimistic aggregation (justified by asymmetric error costs: missing a good opportunity costs more than exploring a bad one)
- `conf(o)` = confidence (probability the estimate is real)

Properties: range [0, 1], monotone in all inputs, zero when confidence = 0.

## Graph signals

`OpportunityPressureₜ = max(value(o), discovery_debt)`

`RemainingGraphValueₜ = Σ value(o) + discovery_debt`

over active opportunities.

Discovery debt: `min(1, unscored_signals / (graph_max_nodes / 2)) × remaining_graph_value_threshold`

## Divergence threshold

`τ_d(t) = τ₀ + a(1 - Cₜ)`

Where (derived from configuration):

- `τ₀ = remaining_graph_value_threshold / 2` (noise floor)
- `a = remaining_graph_value_threshold × commitment_budget / (commitment_budget + exploration_budget)` (alignment swing — proportional to commitment fraction)

Properties: monotonically decreasing in `Cₜ`, range `[τ₀, τ₀ + a]`.

Override: if `Divergence base` and `Divergence alignment factor` are explicitly set in `intent.md`, those values are used instead.

## Recommendation rule

Ralph recommends the next task using:

1. pending task priority
2. task size
3. track bias toward commitment when the floor is not yet satisfied
4. exploration eligibility only when:
   - the linked opportunity value exceeds `τ_d(t)`
   - exploration budget allows it

## Initial floor coverage rule

If the PRD/spec exposes functional requirements as `FR-*` entries, the init stage must ensure every extracted FR is represented by at least one commitment story in `plan.md`.

`requirements.md` is also the planning digest for the rest of the PRD/spec, including product goals, non-goals, UX/interface notes, information architecture, non-functional requirements, and AI system notes. The init stage should carry that information into `intent.md`, `plan.md`, and `graph.md` rather than dropping it.

When extracted `FR-*` entries exist, the contract in `intent.md` must include a functional-requirements completion criterion with the uniquely highest weight.

## Done rule

Ralph is done only when:

1. `Cₜ >= contract_threshold`
2. commitment tasks are complete
3. `OpportunityPressureₜ <= τ_d(t)`
4. `RemainingGraphValueₜ <= remaining_graph_value_threshold`
5. the quiet condition in 3 and 4 has held for `k` stable loops

This is the default operational spec the evaluator and dashboard now implement.
