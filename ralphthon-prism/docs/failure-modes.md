# Failure Modes

## 1. Stale contract scores

Symptoms:

- contract utility does not change even though baseline work was completed

Cause:

- the loop updated code and run-state, but did not update `current_score=` in `intent.md`

Mitigation:

- always update affected criteria after each iteration

## 2. Graph sprawl

Symptoms:

- the graph becomes too large to interpret
- opportunity tracking becomes noisy

Cause:

- new observations are appended forever without summarization

Mitigation:

- enforce caps
- compact the graph
- merge lower-value observations

## 3. Oversized stories

Symptoms:

- loops become slow and hard to verify
- one iteration touches too many areas

Cause:

- tasks were written at medium feature size instead of loop size

Mitigation:

- prefer `size=1`
- reject or split any story above `size=2`

## 4. Exploration starts too early

Symptoms:

- Ralph keeps chasing optional work while the floor remains weak

Cause:

- exploration was promoted before the baseline was strong enough

Mitigation:

- keep the floor gate strict
- require opportunity value to beat the divergence threshold

## 5. Environment readiness is ignored

Symptoms:

- loops fail late because required API keys or variables were missing

Cause:

- missing variables were not reflected in planning

Mitigation:

- use `environment.md` as part of planning and execution
- surface missing variables in blockers when they matter

## 6. Run-state drifts from the live evaluator

Symptoms:

- the dashboard and run-state disagree

Cause:

- run-state was updated manually or partially

Mitigation:

- trust live evaluator output for derived metrics
- repair and validate the state before and after each loop

## 7. Stale selected story blocks preflight

Symptoms:

- preflight fails repeatedly with missing verification evidence for a selected story
- recovery runs over and over without starting real work

Cause:

- a previous loop left `Selected story` populated but did not record verification fields like `Verification commands`

Mitigation:

- clear stale selected-story state during local reconcile
- regenerate `current-task.md` from the live evaluator recommendation
- stop after a bounded number of consecutive preflight failures instead of retrying forever

## 8. Retry churn hides real progress

Symptoms:

- the terminal shows many attempts even though very few real iterations completed
- users think Ralph is “on iteration 14” when it is still working on iteration 3

Cause:

- failed preflight or recovery attempts were being counted like real loop passes

Mitigation:

- count only passes that reach execution toward the requested loop total
- show attempt count separately from completed execution passes
