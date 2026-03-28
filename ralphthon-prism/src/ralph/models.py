from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Criterion:
    name: str
    weight: float
    score: float


@dataclass(frozen=True)
class IntentContract:
    criteria: tuple[Criterion, ...]
    anti_goals: tuple[str, ...] = ()

    def utility(self) -> float:
        """Weighted arithmetic mean of criteria scores.

        Mathematical properties:
        - Domain: [0, 1] (each score ∈ [0,1], each weight > 0)
        - Monotone: ∂utility/∂score_i = weight_i / Σweights > 0
        - Normalized: utility = 1.0 iff all scores = 1.0
        """
        total_weight = sum(criterion.weight for criterion in self.criteria)
        if total_weight <= 0:
            return 0.0
        weighted_sum = sum(criterion.weight * criterion.score for criterion in self.criteria)
        return weighted_sum / total_weight


@dataclass(frozen=True)
class Budget:
    commitment: float
    exploration: float


@dataclass(frozen=True)
class Thresholds:
    contract: float
    divergence_base: float
    divergence_alignment_factor: float

    @classmethod
    def from_config(
        cls,
        *,
        contract: float = 0.9,
        commitment_budget: float = 10.0,
        exploration_budget: float = 2.0,
        remaining_graph_value_threshold: float = 0.15,
    ) -> Thresholds:
        """Derive divergence parameters from project configuration.

        Instead of choosing arbitrary base/factor values, we compute them:

        noise_floor = graph_quiet_threshold / 2
            An individual opportunity below half the "graph is quiet" level
            is indistinguishable from noise. This is the minimum bar even
            when there is nothing else to do.

        alignment_swing = graph_quiet_threshold × commitment_fraction
            The additional threshold above the noise floor when the floor
            still needs work. Proportional to how much of the total budget
            is commitment work — more commitment stories means each detour
            is proportionally more costly, so the bar for exploration is higher.

            More exploration budget → lower commitment_fraction → lower swing
            → easier to explore. This correctly captures the user's intent:
            allocating more exploration budget means they WANT more exploration.

        Resulting threshold formula:
            threshold(u) = noise_floor + alignment_swing × (1 - u)

        With defaults (commitment=10, exploration=2, graph_threshold=0.15):
            noise_floor = 0.075
            commitment_fraction = 10/12 ≈ 0.833
            alignment_swing = 0.15 × 0.833 ≈ 0.125
            At utility=0.0: threshold ≈ 0.200
            At utility=0.5: threshold ≈ 0.138
            At utility=1.0: threshold = 0.075
        """
        noise_floor = remaining_graph_value_threshold / 2.0
        total_budget = commitment_budget + exploration_budget
        commitment_fraction = commitment_budget / max(1.0, total_budget)
        alignment_swing = remaining_graph_value_threshold * commitment_fraction
        return cls(
            contract=contract,
            divergence_base=noise_floor,
            divergence_alignment_factor=alignment_swing,
        )


@dataclass(frozen=True)
class ScoringWeights:
    """Convex combination weights for opportunity scoring.

    Mathematical properties:
    - relevance_weight + impact_weight = 1.0 (partition of unity)
    - Both weights ∈ (0, 1) (both dimensions always contribute)
    - score = w_r × relevance + w_i × impact ∈ [0, 1]

    The weights shift with project stage via for_stage():
    - Early (utility~0): impact-heavy — exploration is valuable, cast wider net
    - Late (utility~1): relevance-heavy — stay focused on the Building Toward goal

    The shift range [0.4, 0.6] is bounded to ensure neither dimension is ever
    ignored. The 0.2 swing means at most a 50% relative change in weight
    (from 0.4 to 0.6), which is enough to bias without dominating.
    """

    relevance_weight: float = 0.5
    impact_weight: float = 0.5

    @classmethod
    def for_stage(cls, contract_utility: float) -> ScoringWeights:
        """Linear interpolation between exploration-favoring and focus-favoring weights.

        relevance_weight = 0.4 + 0.2 × utility
        impact_weight    = 0.6 - 0.2 × utility

        The 0.2 swing controls how much the weights shift across the project
        lifecycle. The value is bounded by two failure modes:

        - Too small (e.g., 0.1 → 45/55 to 55/45): The shift is cosmetic.
          Weights are nearly equal the entire project, so the stage-adaptive
          behavior provides no real signal.
        - Too large (e.g., 0.3 → 30/70 to 70/30): Early projects nearly
          ignore relevance (30%), missing goal-aligned opportunities. Late
          projects nearly ignore impact (30%), missing significant improvements.

        At 0.2, the swing is large enough to meaningfully change which
        opportunities clear the threshold at different stages, but small
        enough that neither dimension is ever starved (minimum 40%).

        Properties:
        - Monotone: ∂relevance_weight/∂utility = 0.2 > 0
        - Bounded: both weights ∈ [0.4, 0.6]
        - Partition of unity: weights always sum to 1.0
        """
        clamped = max(0.0, min(1.0, contract_utility))
        relevance = 0.4 + 0.2 * clamped
        return cls(relevance_weight=relevance, impact_weight=1.0 - relevance)


CONFIDENCE_LEVELS: dict[str, float] = {"low": 0.3, "medium": 0.6, "high": 0.9}


# Bio-inspired constants: Dormant Pool (Hsp90) + Lessons (CRISPR)
DORMANT_POOL_CAP = 10
DORMANT_COOLDOWN_LOOPS = 3
DORMANT_REEVAL_PERIODIC_LOOPS = 4
DORMANT_REEVAL_UTILITY_DELTA = 0.03

LESSON_BUDGET = 5
LESSON_TTL = {"high": 12, "medium": 6, "low": 3}
