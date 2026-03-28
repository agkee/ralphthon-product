# How Ralph Decides What to Build Next

This document explains Ralph's scoring system in plain language. It's designed for anyone on the team — you don't need a math background to follow it.

We'll walk through one complete example from start to finish.

---

## The One-Sentence Version

Ralph builds the spec first (the "floor"), but if it discovers something genuinely better along the way, it's allowed to take a detour — as long as the math says it's worth it.

---

## The Core Question

Every iteration, Ralph faces one decision:

> **"Should I keep building the spec, or pause to explore this opportunity I just discovered?"**

The scoring system exists to answer this question with numbers instead of gut feelings. Here's how, step by step, using one running example.

---

## Step 1: How Complete Is the Floor?

Ralph tracks progress on the original spec using a simple weighted average called **contract utility**.

Think of it like a report card. You have several criteria (e.g., "core features work", "UX feels right", "tests pass"), each with a weight reflecting importance and a score from 0 to 1.

```
Our example project:
  Feature completeness    weight: 0.4   score: 0.6
  UX quality              weight: 0.2   score: 0.4
  Test coverage           weight: 0.2   score: 0.8
  Non-functional quality  weight: 0.2   score: 0.5

  Contract utility = (0.4×0.6 + 0.2×0.4 + 0.2×0.8 + 0.2×0.5) / (0.4+0.2+0.2+0.2)
                   = (0.24 + 0.08 + 0.16 + 0.10) / 1.0
                   = 0.58
```

**The floor is 58% built.** Ralph needs to reach 90% (the configurable threshold) before it can consider itself done.

We'll carry this 0.58 forward through every remaining step.

---

## Step 2: How Do the Weights Work?

Before we score an opportunity, we need to know how Ralph weighs things. Ralph uses two dimensions for scoring:

- **Relevance** — does this serve our strategic goal?
- **Impact** — would a user notice the improvement?

The weight given to each one **shifts with how complete the floor is**:

```
Early (utility = 0%):   relevance 40%, impact 60%  → explore broadly
Mid   (utility = 50%):  relevance 50%, impact 50%  → balanced
Late  (utility = 100%): relevance 60%, impact 40%  → stay focused
```

The formula is simple:

```
relevance weight = 40% + 20% × utility
impact weight    = 100% - relevance weight
```

**In our example** (utility = 0.58):

```
relevance weight = 40% + 20% × 0.58 = 40% + 11.6% = 51.6%
impact weight    = 100% - 51.6% = 48.4%
```

**Why this makes sense:** At the start, you don't know what you don't know. High-impact discoveries are valuable even if they're not perfectly aligned. By the end, you've learned a lot — you should only pursue things that directly serve the goal.

**Why 20% swing specifically?** The swing is bounded by two failure modes. Too small (10%) and the weights barely change — the system is "dynamic" in name only. Too large (30%) and early projects nearly ignore relevance (30% weight) while late projects nearly ignore impact (30% weight), starving each dimension at the wrong time. At 20%, the shift is large enough to meaningfully change which opportunities clear the threshold, but small enough that neither dimension ever drops below 40%.

---

## Step 3: How Valuable Is This Opportunity?

While building story 4, Ralph notices: "The transition between the form and the results page feels abrupt — users would benefit from a progress indicator that builds anticipation." It records this as an opportunity in the knowledge graph.

The agent scores the opportunity on two dimensions plus confidence:

### Relevance: "Does this serve our goal?"

| Score | What it means |
|-------|--------------|
| 0.0 – 0.2 | Tangential. Barely connects to what we're trying to achieve. |
| 0.3 – 0.5 | Indirect. Helps the goal but through a side path. |
| 0.6 – 0.8 | Direct. Clearly advances what we're building toward. |
| 0.9 – 1.0 | Core. This IS the goal. |

### Impact: "Would a user notice?"

| Score | What it means |
|-------|--------------|
| 0.0 – 0.2 | Polish. Minor refinement, barely noticeable. |
| 0.3 – 0.5 | Improvement. Users would notice, but not transformative. |
| 0.6 – 0.8 | Significant. Changes how the product feels or works. |
| 0.9 – 1.0 | Transformative. Fundamentally different experience. |

### Confidence: "How sure are we?"

| Level | Value | When to use |
|-------|-------|-------------|
| Low | 0.3 | "I noticed something but haven't validated it" |
| Medium | 0.6 | "Related work I've done supports this" |
| High | 0.9 | "I built something that directly proves this" |

### The Calculation

The agent scores the progress indicator opportunity as:
- **relevance = 0.7** (directly serves the goal — smooth UX drives conversion)
- **impact = 0.6** (users would clearly notice the improvement)
- **confidence = medium (0.6)** (the agent built the form and saw the gap firsthand)

Now Ralph computes the opportunity value in two steps:

**Step A — Score:** Combine relevance and impact using the weights from Step 2.

```
score = 0.516 × 0.7  +  0.484 × 0.6
      = 0.361  +  0.290
      = 0.651
```

The weighted score is **0.651**. This reflects that at 58% floor completion, relevance and impact are roughly equally important.

**Step B — Value:** Multiply by confidence to get the final value.

```
value = 0.651 × 0.6 = 0.39
```

The opportunity value is **0.39**. Now we need to know: is that enough to justify a detour?

---

## Step 4: Should We Explore It?

Ralph computes a **threshold** — the minimum value an opportunity needs to justify pausing spec work. This threshold changes based on how complete the floor is:

```
                    "How valuable must an
                     opportunity be to
                     justify a detour?"

    High bar ┤  ╲
             │    ╲
             │      ╲
    Low bar  ┤        ╲──────────
             │
             ┼─────────────────────
             0%    50%    100%
                Floor completeness
```

**Early in the project** (floor barely started): The bar is higher. Ralph says: "You have a lot of spec work to do. This opportunity better be really good to justify pausing."

**Late in the project** (floor nearly done): The bar is lower. Ralph says: "The spec is almost built. Even a moderately good opportunity is worth a look."

### Where the Threshold Comes From

The threshold is derived from your project's configuration — not from magic numbers:

```
noise floor = "quiet graph" threshold ÷ 2
commitment fraction = commitment budget ÷ total budget
swing = "quiet graph" threshold × commitment fraction
threshold = noise floor + swing × (1 - utility)
```

**In our example** (with defaults: graph threshold=0.15, commitment budget=10, exploration budget=2):

```
noise floor          = 0.15 ÷ 2 = 0.075
commitment fraction  = 10 ÷ 12 = 0.833
swing                = 0.15 × 0.833 = 0.125
threshold            = 0.075 + 0.125 × (1 - 0.58)
                     = 0.075 + 0.125 × 0.42
                     = 0.075 + 0.053
                     = 0.128
```

The threshold is **0.128**.

### The Decision

```
opportunity value (0.39) > threshold (0.128)?

YES → Explore it.
```

Ralph pauses spec work and builds the progress indicator. The value (0.39) clears the bar (0.128) comfortably — this opportunity is worth the detour.

**What if the scores were lower?** Say relevance=0.2, impact=0.2, confidence=low (0.3):

```
score = 0.516 × 0.2 + 0.484 × 0.2 = 0.20
value = 0.20 × 0.3 = 0.06

0.06 > 0.128? NO → Keep building the spec.
```

A low-relevance, low-impact hunch with weak evidence correctly gets rejected.

---

## Step 5: When Is Ralph Done?

Ralph declares "done" only when ALL of these are true at the same time, for 3 iterations in a row:

| Condition | What it checks |
|-----------|---------------|
| Floor is built | Contract utility ≥ 90% (configurable) |
| Spec is complete | All planned commitment tasks are done |
| No hot opportunities | Best opportunity value ≤ threshold |
| Graph is quiet | Total remaining opportunity value is low |
| Stable | The above has been true for 3 loops straight |

**Why 3 loops?** One quiet loop could be a fluke. Three in a row means the system has genuinely converged — there's nothing left worth building.

---

## What Makes This System Not Arbitrary?

Three things:

### 1. Numbers Come From Configuration, Not Gut Feelings

Every number in the pipeline traces to a source:

| Number | Where it comes from |
|--------|-------------------|
| Relevance, impact, confidence | Set by the agent using the rubric tables above |
| Scoring weights | Computed from contract utility (the floor progress) |
| Noise floor | Derived from your "quiet graph" threshold setting |
| Alignment swing | Derived from your exploration budget ratio |
| Contract utility | Weighted average of your criteria scores |

Change your exploration budget from 2 to 5? The threshold automatically drops — more budget means more willingness to explore.

### 2. Every Formula Has a Known Mathematical Property

| Property | What it guarantees |
|----------|-------------------|
| Bounded [0, 1] | No score ever goes negative or above 100% |
| Monotone | Better inputs always produce better (or equal) outputs |
| Weights sum to 1 | The system can't accidentally ignore a dimension |
| Zero confidence = zero value | No evidence means no action, period |
| Threshold decreases with progress | Always gets easier to explore as you approach completion |

These aren't just claims — they're verified by 15 automated tests that check every combination.

### 3. The Decision Rule Is Grounded in Decision Theory

The `max(expected_value, score) × confidence` formula is a standard approach called **expected utility with asymmetric error costs**. In plain English:

- **Missing a good opportunity** costs a lot (the product is permanently worse)
- **Exploring a bad opportunity** costs a little (one wasted iteration)

When missing things is expensive and trying things is cheap, theory says: be optimistic about value, then discount by confidence. That's exactly what Ralph does.

---

## Quick Reference: The Full Pipeline (Our Example)

```
    ┌────────────────────────────────────────────┐
    │         WHAT THE AGENT SETS                 │
    │                                             │
    │   relevance  = 0.7   (serves the goal?)     │
    │   impact     = 0.6   (user would notice?)   │
    │   confidence = medium, 0.6 (how sure?)      │
    └──────────────────┬─────────────────────────┘
                       │
                       ▼
    ┌────────────────────────────────────────────┐
    │       WHAT THE EVALUATOR COMPUTES           │
    │                                             │
    │   utility = 0.58 (floor 58% built)          │
    │                                             │
    │   weights: relevance 51.6%, impact 48.4%    │
    │                                             │
    │   score = 0.516 × 0.7 + 0.484 × 0.6        │
    │        = 0.651                              │
    │                                             │
    │   value = 0.651 × 0.6 = 0.39               │
    │                                             │
    │   threshold = 0.075 + 0.125 × 0.42           │
    │            = 0.128                          │
    └──────────────────┬─────────────────────────┘
                       │
                       ▼
    ┌────────────────────────────────────────────┐
    │          THE DECISION                       │
    │                                             │
    │   0.39 > 0.128?  YES → Explore it.          │
    │                                             │
    └────────────────────────────────────────────┘
```

---

## Common Questions

**Q: Can the threshold be overridden?**
Yes. If you set `Divergence base` and `Divergence alignment factor` explicitly in `intent.md`, those values are used instead of the derived ones. Useful for fine-tuning per project.

**Q: What if I want Ralph to explore more / less?**
Increase the `Exploration budget` in `intent.md` — threshold drops, more exploration. Decrease it — threshold rises, less exploration. You can also raise the `Remaining graph value threshold` to raise the noise floor.

**Q: What stops the agent from gaming the scores?**
The prompt rules explicitly forbid it: "Reducing an above-threshold opportunity's score without building its exploration story is gaming the system." And the done gate requires 3 consecutive stable loops — you can't rush to completion by zeroing out opportunities.

**Q: Why two dimensions instead of one?**
One number ("how good is this?") hides whether an opportunity is good because it's relevant OR because it's impactful. These are different things. A highly relevant but low-impact opportunity (polish that serves the goal) is different from a low-relevance but high-impact opportunity (big improvement that's tangential). Two dimensions let the weights reflect which matters more at this stage of the project.

**Q: What is "discovery debt"?**
When the knowledge graph has observations and constraints that haven't been evaluated into scored opportunities, Ralph estimates how much value might be hiding in that unprocessed information. This prevents it from declaring "nothing to explore" when it simply hasn't looked.

**Q: What does `max(expected_value, score)` mean?**
Sometimes the agent has a gut feeling about an opportunity's worth (`expected_value`) that doesn't decompose neatly into relevance + impact. Other times the dimensional scores are more informative. Ralph takes whichever estimate is higher, then discounts by confidence. This is called "optimistic aggregation" — it's the right choice when missing something good is more costly than trying something mediocre.
