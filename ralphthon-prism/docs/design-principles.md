# Design Principles

## 1. The floor is sacred

The user’s explicit request is the minimum acceptable outcome. Ralph can discover better directions, but it should never trade away the floor to chase novelty.

## 2. Small loops win

The default Ralph model optimizes for very small stories. Each loop should feel like one clean slice of progress, not a medium-sized feature batch.

## 3. The graph must stay usable

The graph is essential, but it must stay compact. A graph that grows without bound stops being a discovery surface and turns into noise.

## 4. Exploration must earn its place

Exploration is not freeform creativity. It should be justified by:

- graph evidence
- live opportunity value
- baseline safety
- available exploration budget

## 5. Live math should drive control decisions

Ralph’s control loop should be powered by computed values, not stale narrative state. The evaluator is the source of truth for derived metrics.

## 6. Fresh context every loop

Each loop should start from the saved Ralph state and load only the repo context needed for one story. This keeps the harness lightweight and reduces accidental drift.

## 7. Default state should stay small

The default writable state is:

- `intent.md`
- `plan.md`
- `environment.md`
- `graph.md`
- `run-state.md`
- `progress.txt`

Everything else should be generated or optional.
