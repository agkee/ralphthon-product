#!/bin/bash
set -euo pipefail

PROJECT_DIR="${1:-$PWD}"
RALPH_DIR="$PROJECT_DIR/.ralph"

mkdir -p "$RALPH_DIR"

if [[ ! -f "$RALPH_DIR/intent.md" ]]; then
  cat > "$RALPH_DIR/intent.md" <<'EOF'
# Intent

## Summary
- Project:
- User outcome:

## Source Inputs
- PRD or spec files:
- Repository signals:
- Missing context:

## Original Spec Floor
- Non-negotiable outcomes:
- Explicit scope floor:

## Required Criteria
- [ ] Functional requirements coverage and completion | weight=0.4 | current_score=0.0 | notes=
- [ ] Core behavior is correct and tested | weight=0.2 | current_score=0.0 | notes=
- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.0 | notes=
- [ ] Interface quality and usability meet the floor | weight=0.15 | current_score=0.0 | notes=
- [ ] Documentation and developer workflow stay current | weight=0.1 | current_score=0.0 | notes=

## Anti-Goals
- 

## Budget
- Commitment budget: 10
- Exploration budget: 4

## Thresholds
- Contract threshold: 0.9
- Stable iterations required: 3
- Remaining graph value threshold: 0.15
- Graph max nodes: 20
- Graph max edges: 30
- Active opportunity cap: 5
- Story max size: 2
EOF
fi

if [[ ! -f "$RALPH_DIR/plan.md" ]]; then
  cat > "$RALPH_DIR/plan.md" <<'EOF'
# Plan

## Commitment Task Pool
- [ ] `story:define-baseline` | priority=1 | size=1 | title=Define the first baseline slice | outcome=The repo has a concrete first implementation slice tied to the floor | acceptance=A single narrow baseline story is clear enough to implement next loop | source=PRD floor, README, repo entrypoints | test_plan=Add or update the smallest targeted test coverage that proves the baseline slice is ready to implement safely

## Exploration Task Pool
- (none)

## Reprioritization Notes
- Last reprioritized iteration: 0
- Why the current top tasks are on top:
EOF
fi

if [[ ! -f "$RALPH_DIR/environment.md" ]]; then
  cat > "$RALPH_DIR/environment.md" <<'EOF'
# Environment

## Sources
- Loaded env files: (none)
- Inventory generated from: repo scan found no explicit env references
- Generated at:
- Secret values stored in Ralph state: no

## Available Variables
- (none)

## Inferred Required Variables
- (none)

## Missing Variables
- (none)

## Notes
- Use `.env.ralph` for project secrets Ralph should load during init and execution.
- Do not copy secret values into `.ralph/` files; record variable names and readiness only.
- If a required variable is missing, Ralph init should treat it as missing context and reflect that in intent, evidence, or planning notes.
EOF
fi

if [[ ! -f "$RALPH_DIR/graph.md" ]]; then
  cat > "$RALPH_DIR/graph.md" <<'EOF'
# Graph

## Iteration Snapshot
- Iteration: 0
- Graph delta summary:
- New nodes: 0
- New edges: 0

## Goals
- `goal:baseline` | notes=Deliver the first working baseline slice

## Constraints
- (none)

## Observations
- (none)

## Active Opportunities
- (none)

## Promoted Opportunities
- (none)

## Edges
- (none)
EOF
fi

if [[ ! -f "$RALPH_DIR/run-state.md" ]]; then
  cat > "$RALPH_DIR/run-state.md" <<'EOF'
# Run State

## Current
- Iteration: 0
- Selected story:
- Track:
- Reason:

## Metrics
- Contract utility: 0.0
- Opportunity pressure: 0.0
- Remaining graph value: 0.0
- Divergence threshold: 0.0

## Decisions
- Top opportunity:
- Next task:
- Next task track:

## Verification
- Unit tests:
- Integration tests:
- End-to-end/browser:
- Build:
- Lint/typecheck:
- Manual/browser review:
- Story test updates:
- Verification commands:

## Completion
- Stable loops: 0
- Baseline floor satisfied: false
- Original spec complete: false
- Done: false

## Iteration Delta
- New graph nodes: 0
- New graph edges: 0
- Graph delta: 0.0
EOF
fi

if [[ ! -f "$RALPH_DIR/evaluator.md" ]]; then
  cat > "$RALPH_DIR/evaluator.md" <<'EOF'
# Evaluator

## Summary
- Contract utility: 0.0
- Divergence threshold: 0.0
- Baseline floor satisfied: false
- Original spec complete: false
- Done: false

## Graph
- Opportunity pressure: 0.0
- Remaining graph value: 0.0
- Top opportunity:
- Top opportunity value: 0.0

## Recommendation
- Next task:
- Next task track:
- Next task priority: 0
- Next task size: 0

## Stability
- Stable loops: 0
- Stable loops required: 3
- Graph delta: 0.0

## Blockers
- none
EOF
fi

echo "Bootstrapped Ralph Markdown state in $RALPH_DIR"
