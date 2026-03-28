# Architecture

Ralph’s default architecture is intentionally compact.

## Visual overview

![Ralph architecture overview](assets/ralph-architecture.svg)

## System diagram

```mermaid
flowchart LR
    subgraph A["Project inputs"]
        A1["Repository"]
        A2["PRD or spec"]
        A3[".env files"]
    end

    subgraph B["Planning stage"]
        B1["Init wrapper"]
        B2["Bootstrap"]
        B3["Environment inventory"]
        B4["Requirements inventory"]
        B5["Planning agent"]
    end

    subgraph C["Persistent Ralph state"]
        C1["intent.md"]
        C2["plan.md"]
        C3["requirements.md"]
        C4["environment.md"]
        C5["graph.md"]
        C6["run-state.md"]
        C7["current-task.md"]
        C8["skills/*.md"]
        C9["evaluator.md"]
    end

    subgraph D["Execution loop"]
        D1["Fresh-context reload"]
        D2["Local reconcile"]
        D3["Live evaluator"]
        D4["Next-task recommendation"]
        D5["Write current-task brief"]
        D6["One-story implementation"]
        D7["Verification"]
        D8["State updates"]
    end

    subgraph E["Outputs"]
        E1["Dashboard"]
        E2["progress.txt"]
        E3["Complete"]
    end

    A1 --> B1
    A2 --> B1
    A3 --> B3
    B1 --> B2
    B2 --> B3
    B3 --> B4
    B4 --> B5
    B5 --> C1
    B5 --> C2
    B5 --> C3
    B5 --> C4
    B5 --> C5
    B5 --> C6
    B1 --> C8
    B5 --> C9
    C1 --> D1
    C2 --> D1
    C3 --> D1
    C4 --> D1
    C5 --> D1
    C6 --> D1
    C8 --> D1
    C9 --> D1
    D1 --> D2
    D2 --> C7
    D2 --> C9
    D2 --> D3
    D3 --> D4
    D4 --> D5
    D5 --> C7
    C7 --> D6
    D6 --> D7
    D7 --> D8
    D8 --> C1
    D8 --> C2
    D8 --> C5
    D8 --> C6
    D8 --> E2
    D3 --> E1
    D3 --> F1["Contract utility >= threshold"]
    D3 --> F2["Commitment tasks complete"]
    D3 --> F3["Opportunity pressure <= divergence threshold"]
    D3 --> F4["Remaining graph value <= threshold"]
    D3 --> F5["Stable loops >= 3"]
    F1 --> F{"All done-gate checks true?"}
    F2 --> F
    F3 --> F
    F4 --> F
    F5 --> F
    F -- "continue" --> D4
    F -- "stop" --> E3

    classDef input fill:#f4f1ea,stroke:#9a7b4f,color:#2e2418,stroke-width:1.5px;
    classDef stage fill:#eef6ff,stroke:#3b82f6,color:#0f172a,stroke-width:1.5px;
    classDef loop fill:#f3fff4,stroke:#22c55e,color:#052e16,stroke-width:1.5px;
    classDef output fill:#fdf2f8,stroke:#ec4899,color:#4a044e,stroke-width:1.5px;
    classDef gate fill:#fff7ed,stroke:#f97316,color:#431407,stroke-width:1.5px;

    class A1,A2,A3 input;
    class B1,B2,B3,B4,B5,C1,C2,C3,C4,C5,C6,C7,C8,C9 stage;
    class D1,D2,D3,D4,D5,D6,D7,D8 loop;
    class E1,E2,E3 output;
    class F,F1,F2,F3,F4,F5 gate;
```

## Loop sequence

```mermaid
sequenceDiagram
    actor U as User
    participant R as Project repo
    participant I as Init or loop wrapper
    participant Q as requirements.md + environment.md
    participant S as Ralph state
    participant K as skills/*.md
    participant V as Validation gate
    participant E as Evaluator
    participant C as current-task.md
    participant X as Agent execution
    participant D as Dashboard

    U->>I: Run init-intent.sh or loop.sh
    I->>R: Read repo, PRD.md, env files
    I->>Q: Refresh requirements and environment inventories
    I->>S: Bootstrap and load state
    I->>K: Sync task skill files
    I->>V: Reconcile local state
    V->>E: Recompute live metrics
    E-->>I: Next task recommendation and done checks
    I->>C: Write one-story execution brief
    C->>X: Minimal task context
    K->>X: Task-specific skill instructions when selected
    X->>R: Implement one tiny story
    X->>S: Update intent, plan, graph, run-state
    I->>V: Reconcile and validate after execution
    V->>E: Refresh evaluator after execution
    E-->>D: Live metrics and blockers
    D-->>U: Operator view
```

## Done state machine

```mermaid
stateDiagram-v2
    [*] --> FloorCheck
    FloorCheck --> CommitmentCheck: Contract utility >= threshold
    FloorCheck --> Running: Contract utility < threshold
    CommitmentCheck --> GraphCheck: Commitment tasks complete
    CommitmentCheck --> Running: Commitment tasks remain
    GraphCheck --> StabilityCheck: Opportunity pressure <= divergence threshold\nand Remaining graph value <= threshold
    GraphCheck --> Running: Graph still has meaningful upside
    StabilityCheck --> Done: Stable loops >= 3
    StabilityCheck --> Running: Stable loops < 3
    Running --> FloorCheck: Next loop
    Done --> [*]
```

## Main pieces

### 1. Intent contract

`intent.md` defines:

- the project summary
- the user outcome
- source inputs such as a PRD
- the explicit scope floor
- required criteria with weights and current scores
- budgets and thresholds

This is Ralph’s baseline contract with the user.

### 2. Task pool

`plan.md` contains two task pools:

- commitment tasks
- exploration tasks

Ralph does not assume the initial order is final. It reprioritizes the pool every loop. The default bias is toward very small stories, ideally `size=1`.
During init, every extracted `FR-*` from `requirements.md` must be represented by at least one commitment story.
Tasks can also carry optional `kind=` and `skill=` fields. In the default setup, visual frontend work is routed to `skill=taste-skill`.

### 3. Environment inventory

`environment.md` is generated from env files, env examples, and code references. It records:

- available variables
- inferred required variables
- missing variables

This keeps environment readiness visible during planning and execution without leaking secrets.

### 3a. Task skills

`.ralph/skills/` is a generated mirror of shared `SKILL.md` files Ralph can use for one story.

In the default setup:

- design tasks can use `taste-skill`
- the skill file is mirrored into `.ralph/skills/taste-skill/SKILL.md`
- `current-task.md` points to that file so Codex and Claude can load the same instructions

### 3b. Requirements inventory

`requirements.md` is generated from PRD/spec files. It records:

- summarized product goals
- non-goals
- UX and interface notes
- information architecture
- non-functional requirements
- AI system notes
- extracted `FR-*` entries

Init and validation use it to ensure the full floor is present in the initial commitment pool and that the rest of the PRD is still reflected in the contract and graph.

### 4. Compact knowledge graph

`graph.md` is the discovery mechanism. The default graph contains:

- goals
- constraints
- observations
- active opportunities
- promoted opportunities
- optional edges

The graph is bounded by configured caps. Ralph is expected to summarize or merge lower-value observations instead of letting the graph grow indefinitely.
The compactor enforces the total node cap across goals, constraints, observations, and active opportunities, including the fallback baseline goal when no explicit goal has been written yet.
Edges are optional in the default model. They are mainly explanatory links for dependency, support, or conflict structure, so a healthy graph can still have `0` edges if Ralph has not found a high-signal relationship worth recording.

### 4a. Validation gate

Before Ralph validates loop state, it runs a local reconcile pass that:

- repairs schema drift
- syncs requirements coverage
- mirrors task skills
- compacts the graph
- regenerates `evaluator.md`
- syncs derived `run-state.md` fields
- rewrites `current-task.md`

This keeps validation focused on real state problems instead of stale derived values.
If preflight keeps failing anyway, Ralph now stops after a bounded number of retries instead of looping forever.

### 5. Run state

`run-state.md` is the writable execution snapshot. It tracks:

- current iteration
- selected story
- core live metrics
- verification results
- completion state
- current graph delta

### 6. Evaluator

`evaluator.md` is generated from the state. It is Ralph’s live control report.

It computes:

- contract utility
- divergence threshold
- opportunity pressure
- remaining graph value
- top opportunity
- next task recommendation
- stable loop count
- done blockers

## Control loop

1. Read the Ralph state.
2. Refresh the environment inventory.
3. Repair and validate the state if needed.
4. Recompute the evaluator.
5. Pick one tiny next task.
6. Execute and verify it.
7. Update intent, plan, graph, and run-state.
8. Recompute the evaluator again.
9. Continue until done.

## Why the graph still matters

The graph remains central, but the default model keeps it small.

Ralph uses the graph to answer:

- what constraints are shaping the roadmap now?
- what observations changed the project understanding?
- what active opportunities are still worth attention?
- is there real upside that justifies exploration?

The graph is not passive memory and it is not a full research ontology. It is a compact discovery surface that stays usable under real project pressure.
