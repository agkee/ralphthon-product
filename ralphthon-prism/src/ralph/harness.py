"""Core scoring functions for Ralph's divergence mechanism.

Mathematical basis: Multi-Attribute Utility Theory (MAUT) with
asymmetric error cost optimization.

All functions in this module satisfy these invariants:
- Inputs and outputs are bounded to [0, 1]
- All scoring functions are monotonically increasing in each input
- The divergence threshold is monotonically decreasing in contract utility
- Opportunity value uses optimistic aggregation (max) because the cost
  of missing a good opportunity (product is strictly worse) exceeds the
  cost of exploring a bad one (one wasted iteration)
"""

from __future__ import annotations

from .models import CONFIDENCE_LEVELS, ScoringWeights, Thresholds


def score_opportunity(
    relevance: float,
    impact: float,
    weights: ScoringWeights,
) -> float:
    """Weighted sum of opportunity dimensions (convex combination).

    score = w_r × relevance + w_i × impact

    Properties:
    - Range: [0, 1] since w_r + w_i = 1 and inputs ∈ [0, 1]
    - Monotone in both inputs: ∂score/∂relevance = w_r > 0
    - Linear: score(αx + βy) = α·score(x) + β·score(y)
    """
    return weights.relevance_weight * relevance + weights.impact_weight * impact


def divergence_threshold(contract_utility: float, thresholds: Thresholds) -> float:
    """Minimum opportunity value that justifies exploring instead of committing.

    threshold(u) = base + factor × (1 - u)

    This is a linear function of utility with:
    - At utility=0: threshold = base + factor (maximum — high bar for exploration)
    - At utility=1: threshold = base (minimum — low bar, free to explore)

    Properties:
    - Monotonically decreasing: ∂threshold/∂utility = -factor ≤ 0
    - Range: [base, base + factor]
    - Derivable from configuration via Thresholds.from_config()

    The base (noise floor) and factor (alignment swing) can be derived from:
    - remaining_graph_value_threshold: defines "quiet graph"
    - exploration budget ratio: more exploration budget → lower swing → easier to explore
    See Thresholds.from_config() for the derivation.
    """
    return thresholds.divergence_base + thresholds.divergence_alignment_factor * (1.0 - contract_utility)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def resolve_confidence(confidence_input: float | str) -> float:
    """Resolve confidence from an explicit float or a level name.

    Levels map to equally-spaced terciles of [0, 1]:
    - low = 0.3  (noticed something, not validated)
    - medium = 0.6  (adjacent evidence supports it)
    - high = 0.9  (direct implementation evidence)

    The spacing (0.3 apart) means each level represents a qualitative
    step in evidence strength. The gap from 0 to low (0.3) represents
    "no evidence at all" vs "some signal." Unknown strings default to
    medium (0.6) as a conservative center estimate.
    """
    if isinstance(confidence_input, str):
        return CONFIDENCE_LEVELS.get(confidence_input.strip().lower(), 0.6)
    return _clamp01(confidence_input)


def opportunity_value(
    *,
    expected_value: float,
    confidence: float,
    relevance: float,
    impact: float,
    weights: ScoringWeights,
) -> float:
    """Expected utility of an opportunity.

    value = max(expected_value, score) × confidence

    Two independent value estimates compete:
    - expected_value: the agent's direct assessment ("I think this is worth X")
    - score: dimensional decomposition (w_r × relevance + w_i × impact)

    We take max() (optimistic aggregation) because:
    - The two estimates measure the same thing from different angles
    - The cost of a false negative (missing a good opportunity) is high
      (product is permanently worse)
    - The cost of a false positive (exploring a low-value opportunity) is low
      (one wasted iteration, recoverable)
    - This is the standard approach when error costs are asymmetric
      (decision theory: minimax regret under asymmetric loss)

    Confidence acts as the probability that the value estimate is real,
    making this an expected utility calculation: E[U] = P(real) × U.

    Properties:
    - Range: [0, 1]
    - Monotone in every input (increasing relevance, impact, EV, or
      confidence never decreases value)
    - value = 0 when confidence = 0 (no evidence → no value)
    """
    inferred_score = score_opportunity(relevance, impact, weights)
    return max(expected_value, inferred_score) * confidence
