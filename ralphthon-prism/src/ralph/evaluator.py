from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from .harness import divergence_threshold, opportunity_value, resolve_confidence
from .markdown_utils import read_file, extract_section, bullet_lines, is_none_marker, is_placeholder_identifier, float_after, text_after, PLACEHOLDER_IDENTIFIERS
from .models import Budget, Criterion, IntentContract, ScoringWeights, Thresholds
from .progress_tracker import progress_path


@dataclass(frozen=True)
class ParsedTask:
    task_id: str
    priority: float
    size: float
    title: str
    outcome: str
    acceptance: str
    source: str
    test_plan: str
    track: str
    status: str
    rationale: str = ""
    kind: str = ""
    skill: str = ""


@dataclass(frozen=True)
class ParsedOpportunity:
    opportunity_id: str
    relevance: float
    impact: float
    expected_value: float
    confidence: float
    status: str


@dataclass(frozen=True)
class ParsedGraphState:
    goals: tuple[str, ...]
    constraints: tuple[str, ...]
    observations: tuple[str, ...]
    opportunities: tuple[ParsedOpportunity, ...]
    edge_count: int
    new_nodes: int
    new_edges: int

    @property
    def node_count(self) -> int:
        return len(set(self.goals) | set(self.constraints) | set(self.observations) | {opp.opportunity_id for opp in self.opportunities})


@dataclass(frozen=True)
class ParsedRunState:
    iteration: int
    selected_story: str
    selected_track: str
    reason: str
    stable_loops: int
    baseline_floor_satisfied: bool
    original_spec_complete: bool
    done: bool
    verification: dict[str, str]


@dataclass(frozen=True)
class EvaluationResult:
    contract_utility: float
    divergence_threshold: float
    opportunity_pressure: float
    real_opportunity_pressure: float
    discovery_debt_pressure: float
    opportunity_pressure_source: str
    remaining_graph_value: float
    top_opportunity_id: str
    top_opportunity_value: float
    top_opportunity_confidence: float
    next_task_id: str
    next_task_track: str
    next_task_priority: float
    next_task_size: float
    graph_delta: float
    baseline_floor_satisfied: bool
    original_spec_complete: bool
    stable_candidate: bool
    stable_loops: int
    stable_loops_required: int
    missing_environment_variables: tuple[str, ...]
    done: bool
    done_blockers: tuple[str, ...]


def parse_intent(project_dir: Path) -> tuple[IntentContract, Budget, Thresholds, dict[str, float]]:
    text = read_file(project_dir / ".ralph" / "intent.md")
    criteria: list[Criterion] = []
    for line in bullet_lines(extract_section(text, "## Required Criteria")):
        if not line.startswith("- ["):
            continue
        name_match = re.match(r"- \[[ x]\] ([^|]+)\|", line)
        weight_match = re.search(r"weight=(-?\d+(?:\.\d+)?)", line)
        score_match = re.search(r"current_score=(-?\d+(?:\.\d+)?)", line)
        if name_match and weight_match and score_match:
            criteria.append(
                Criterion(
                    name=name_match.group(1).strip(),
                    weight=float(weight_match.group(1)),
                    score=float(score_match.group(1)),
                )
            )
    anti_goals = tuple(
        line[2:].strip()
        for line in bullet_lines(extract_section(text, "## Anti-Goals"))
        if not is_none_marker(line)
    )
    contract = IntentContract(criteria=tuple(criteria), anti_goals=anti_goals)
    budget = Budget(
        commitment=float_after("Commitment budget", text, 10.0),
        exploration=float_after("Exploration budget", text, 2.0),
    )
    remaining_graph_value_threshold = float_after("Remaining graph value threshold", text, 0.15)

    # Derive divergence thresholds from project configuration.
    # If intent.md explicitly sets Divergence base/factor, those values are used.
    # Otherwise, they are computed from the budget and graph threshold.
    # See Thresholds.from_config() for the derivation.
    derived = Thresholds.from_config(
        contract=float_after("Contract threshold", text, 0.8),
        commitment_budget=budget.commitment,
        exploration_budget=budget.exploration,
        remaining_graph_value_threshold=remaining_graph_value_threshold,
    )
    thresholds = Thresholds(
        contract=float_after("Contract threshold", text, 0.8),
        divergence_base=float_after("Divergence base", text, derived.divergence_base),
        divergence_alignment_factor=float_after("Divergence alignment factor", text, derived.divergence_alignment_factor),
    )
    extras = {
        "stable_iterations_required": float_after("Stable iterations required", text, 3.0),
        "remaining_graph_value_threshold": remaining_graph_value_threshold,
        "graph_max_nodes": float_after("Graph max nodes", text, 20.0),
        "graph_max_edges": float_after("Graph max edges", text, 30.0),
        "active_opportunity_cap": float_after("Active opportunity cap", text, 5.0),
        "story_max_size": float_after("Story max size", text, 2.0),
    }
    return contract, budget, thresholds, extras


def parse_plan(project_dir: Path) -> tuple[list[ParsedTask], list[ParsedTask]]:
    text = read_file(project_dir / ".ralph" / "plan.md")
    task_map: dict[str, ParsedTask] = {}

    def _task_rank(task: ParsedTask) -> tuple[int, int, int]:
        return (
            1 if task.status.lower() == "done" else 0,
            sum(1 for field in (task.title, task.outcome, task.acceptance, task.source, task.test_plan, task.rationale) if field),
            int(1000 - task.priority),
        )

    for heading, track in (("## Commitment Task Pool", "commitment"), ("## Exploration Task Pool", "exploration")):
        for line in bullet_lines(extract_section(text, heading)):
            if is_none_marker(line) or not line.startswith("- ["):
                continue
            task_id_match = re.search(r"`([^`]+)`", line)
            priority_match = re.search(r"priority=(-?\d+(?:\.\d+)?)", line)
            size_match = re.search(r"size=(-?\d+(?:\.\d+)?)", line)
            title_match = re.search(r"title=([^|]+)", line)
            outcome_match = re.search(r"outcome=([^|]+)", line)
            acceptance_match = re.search(r"acceptance=([^|]+)", line)
            source_match = re.search(r"source=([^|]+)", line)
            test_plan_match = re.search(r"test_plan=([^|]+)", line)
            rationale_match = re.search(r"rationale=([^|]+)", line)
            kind_match = re.search(r"kind=([^|]+)", line)
            skill_match = re.search(r"skill=([^|]+)", line)
            status_match = re.search(r"status=([^|]+)", line)
            checked = "[x]" in line.lower()
            if not task_id_match or not priority_match:
                continue
            task_id = task_id_match.group(1).strip()
            if is_placeholder_identifier(task_id):
                continue
            task = ParsedTask(
                task_id=task_id,
                priority=float(priority_match.group(1)),
                size=float(size_match.group(1)) if size_match else 1.0,
                title=title_match.group(1).strip() if title_match else task_id,
                outcome=outcome_match.group(1).strip() if outcome_match else "",
                acceptance=acceptance_match.group(1).strip() if acceptance_match else "",
                source=source_match.group(1).strip() if source_match else "",
                test_plan=test_plan_match.group(1).strip() if test_plan_match else "",
                track=track,
                status="done" if checked else (status_match.group(1).strip() if status_match else "pending"),
                rationale=rationale_match.group(1).strip() if rationale_match else "",
                kind=kind_match.group(1).strip() if kind_match else "",
                skill=skill_match.group(1).strip() if skill_match else "",
            )
            existing = task_map.get(task_id)
            if existing is None or _task_rank(task) > _task_rank(existing):
                task_map[task_id] = task
    tasks = list(task_map.values())
    pending = [task for task in tasks if task.status.lower() != "done"]
    return tasks, pending


def parse_graph_state(project_dir: Path) -> ParsedGraphState:
    text = read_file(project_dir / ".ralph" / "graph.md")

    def _ids(heading: str) -> tuple[str, ...]:
        ids: list[str] = []
        for line in bullet_lines(extract_section(text, heading)):
            if is_none_marker(line):
                continue
            match = re.search(r"`([^`]+)`", line)
            if match:
                identifier = match.group(1).strip()
                if not is_placeholder_identifier(identifier):
                    ids.append(identifier)
        return tuple(ids)

    opportunity_map: dict[str, ParsedOpportunity] = {}
    for line in bullet_lines(extract_section(text, "## Active Opportunities")):
        if is_none_marker(line):
            continue
        opportunity_id_match = re.search(r"`([^`]+)`", line)
        if not opportunity_id_match:
            continue
        opportunity_id = opportunity_id_match.group(1).strip()
        if is_placeholder_identifier(opportunity_id):
            continue

        def inline_float(name: str) -> float:
            match = re.search(rf"{name}=(-?\d+(?:\.\d+)?)", line)
            return float(match.group(1)) if match else 0.0

        # Confidence: try float first, then level name
        confidence_raw = inline_float("confidence")
        if confidence_raw == 0.0:
            conf_match = re.search(r"confidence=(\w+)", line)
            if conf_match and conf_match.group(1) in ("low", "medium", "high"):
                confidence_raw = resolve_confidence(conf_match.group(1))

        status_match = re.search(r"status=([^|]+)", line)
        opportunity_map[opportunity_id] = ParsedOpportunity(
            opportunity_id=opportunity_id,
            relevance=inline_float("relevance"),
            impact=inline_float("impact"),
            expected_value=inline_float("expected_value"),
            confidence=confidence_raw,
            status=status_match.group(1).strip() if status_match else "active",
        )

    edge_count = 0
    for line in bullet_lines(extract_section(text, "## Edges")):
        if is_none_marker(line):
            continue
        if re.match(r"- `[^`]+` -> `[^`]+` \| relation=", line):
            edge_count += 1

    snapshot = extract_section(text, "## Iteration Snapshot")
    return ParsedGraphState(
        goals=_ids("## Goals"),
        constraints=_ids("## Constraints"),
        observations=_ids("## Observations"),
        opportunities=tuple(opportunity_map.values()),
        edge_count=edge_count,
        new_nodes=int(float_after("New nodes", snapshot, 0.0)),
        new_edges=int(float_after("New edges", snapshot, 0.0)),
    )


def parse_promoted_story_ids(project_dir: Path) -> set[str]:
    promoted = extract_section(read_file(project_dir / ".ralph" / "graph.md"), "## Promoted Opportunities")
    story_ids: set[str] = set()
    for line in bullet_lines(promoted):
        if is_none_marker(line):
            continue
        match = re.search(r"promoted_to=`([^`]+)`", line)
        if match:
            story_ids.add(match.group(1).strip())
    return story_ids


def parse_run_state(project_dir: Path) -> ParsedRunState:
    text = read_file(project_dir / ".ralph" / "run-state.md")
    current = extract_section(text, "## Current")
    completion = extract_section(text, "## Completion")
    verification = extract_section(text, "## Verification")
    return ParsedRunState(
        iteration=int(float_after("Iteration", current, 0.0)),
        selected_story=text_after("Selected story", current).strip("`"),
        selected_track=text_after("Track", current).strip().lower(),
        reason=text_after("Reason", current),
        stable_loops=int(float_after("Stable loops", completion, 0.0)),
        baseline_floor_satisfied=text_after("Baseline floor satisfied", completion).lower() == "true",
        original_spec_complete=text_after("Original spec complete", completion).lower() == "true",
        done=text_after("Done", completion).lower() == "true",
        verification={
            "unit_tests": text_after("Unit tests", verification),
            "integration_tests": text_after("Integration tests", verification),
            "end_to_end_browser": text_after("End-to-end/browser", verification),
            "build": text_after("Build", verification),
            "lint_typecheck": text_after("Lint/typecheck", verification),
            "manual_browser_review": text_after("Manual/browser review", verification),
            "story_test_updates": text_after("Story test updates", verification),
            "verification_commands": text_after("Verification commands", verification),
        },
    )


def parse_missing_environment_variables(project_dir: Path) -> list[str]:
    text = read_file(project_dir / ".ralph" / "environment.md")
    missing: list[str] = []
    for line in bullet_lines(extract_section(text, "## Missing Variables")):
        if is_none_marker(line):
            continue
        match = re.search(r"`([^`]+)`", line)
        if match:
            missing.append(match.group(1).strip())
    return missing


def _opportunity_tokens(opportunity_id: str) -> set[str]:
    return {opportunity_id.lower(), *[token for token in opportunity_id.lower().split(":") if token]}


def _linked_task_count(opportunity_id: str, tasks: list[ParsedTask]) -> int:
    tokens = _opportunity_tokens(opportunity_id)
    count = 0
    for task in tasks:
        lowered = f"{task.task_id} {task.title} {task.outcome} {task.acceptance} {task.source} {task.rationale}".lower()
        if any(token in lowered for token in tokens):
            count += 1
    return count


def _resolved_opportunity_confidence(opportunity: ParsedOpportunity) -> float:
    """Confidence is now explicit: the agent sets it directly as a float or level."""
    return resolve_confidence(opportunity.confidence)


def _linked_opportunity_value(task: ParsedTask, scored_opportunities: dict[str, float]) -> float:
    lowered = f"{task.task_id} {task.title} {task.outcome} {task.acceptance} {task.source} {task.rationale}".lower()
    linked_value = 0.0
    for opportunity_id, value in scored_opportunities.items():
        tokens = {opportunity_id.lower(), *[token for token in opportunity_id.lower().split(":") if token]}
        if any(token in lowered for token in tokens):
            linked_value = max(linked_value, value)
    return linked_value


def _discovery_debt_pressure(
    graph: ParsedGraphState,
    pending_tasks: list[ParsedTask],
    *,
    original_spec_complete: bool,
    has_active_frontier: bool,
    has_positive_opportunity: bool,
    exploration_budget: float,
    graph_max_nodes: float,
    remaining_graph_value_threshold: float,
) -> float:
    """Synthetic pressure from unprocessed information in the graph.

    When the graph contains observations, constraints, or pending exploration
    tasks that haven't been scored into opportunities, this estimates the
    expected value of that unprocessed information.

    Formula:
        debt = signal_load × remaining_graph_value_threshold

    Where:
        signal_load = unscored_signals / signal_capacity ∈ [0, 1]
        signal_capacity = graph_max_nodes / 2 (half the graph budget)

    Properties:
    - Returns 0 when scored opportunities already exist (no need to guess)
    - Bounded by remaining_graph_value_threshold (can't exceed "graph quiet" level)
    - Proportional to signal count (more unscored signals → more potential value)
    - Scales with configuration (larger graph budget → lower load per signal)
    """
    if has_positive_opportunity:
        return 0.0

    pending_exploration = [task for task in pending_tasks if task.track == "exploration"]
    observation_count = len(graph.observations)
    constraint_count = len(graph.constraints)
    unscored_signals = observation_count + constraint_count + len(pending_exploration)

    if unscored_signals == 0 and not has_active_frontier:
        return 0.0

    # signal_capacity: how many unscored signals represent a "full" graph of unexplored info
    signal_capacity = max(1.0, graph_max_nodes / 2.0)
    signal_load = min(1.0, unscored_signals / signal_capacity)

    # If no active frontier at all, apply a minimum load (the graph has no scored opportunities
    # but may still contain unprocessed information worth evaluating)
    if not has_active_frontier and signal_load < 0.5:
        signal_load = max(signal_load, 0.5)

    return signal_load * remaining_graph_value_threshold


def _stable_history(project_dir: Path) -> dict[int, bool]:
    history: dict[int, bool] = {}
    for line in read_file(progress_path(project_dir)).splitlines():
        iteration_match = re.search(r"\biteration (\d+)\b", line)
        stable_match = re.search(r"\bstable_candidate=(true|false)\b", line)
        if not iteration_match or not stable_match:
            continue
        history[int(iteration_match.group(1))] = stable_match.group(1).lower() == "true"
    return history


def _count_stable_loops(project_dir: Path, *, iteration: int, stable_candidate: bool) -> int:
    if not stable_candidate or iteration <= 0:
        return 0
    history = _stable_history(project_dir)
    count = 1
    previous_iteration = iteration - 1
    while previous_iteration > 0 and history.get(previous_iteration) is True:
        count += 1
        previous_iteration -= 1
    return count


def _choose_next_task(
    pending_tasks: list[ParsedTask],
    *,
    contract_utility: float,
    baseline_floor_satisfied: bool,
    threshold: float,
    exploration_budget: float,
    promoted_story_ids: set[str],
    scored_opportunities: dict[str, float],
) -> tuple[ParsedTask | None, float]:
    if not pending_tasks:
        return None, 0.0

    pending_commitment = [task for task in pending_tasks if task.track == "commitment"]
    pending_exploration = [task for task in pending_tasks if task.track == "exploration"]
    active_promoted_count = len([task for task in pending_exploration if task.task_id in promoted_story_ids])

    def commitment_key(task: ParsedTask) -> tuple[float, float, str]:
        return (task.priority, task.size, task.task_id)

    commitment_candidate = min(pending_commitment, key=commitment_key) if pending_commitment else None

    eligible_exploration: list[tuple[ParsedTask, float]] = []
    for task in pending_exploration:
        linked_value = _linked_opportunity_value(task, scored_opportunities)
        if linked_value <= threshold:
            continue
        if task.task_id not in promoted_story_ids and active_promoted_count >= exploration_budget:
            continue
        eligible_exploration.append((task, linked_value))

    exploration_candidate: ParsedTask | None = None
    exploration_value = 0.0
    if eligible_exploration:
        exploration_candidate, exploration_value = min(
            eligible_exploration,
            key=lambda pair: (pair[0].priority, pair[0].size, -pair[1], pair[0].task_id),
        )

    if commitment_candidate and exploration_candidate:
        if exploration_candidate.priority < commitment_candidate.priority:
            return exploration_candidate, exploration_value
        if exploration_candidate.priority == commitment_candidate.priority and exploration_value > threshold:
            return exploration_candidate, exploration_value
        score = 100.0 - commitment_candidate.priority * 10.0 - commitment_candidate.size
        return commitment_candidate, score
    if commitment_candidate:
        score = 100.0 - commitment_candidate.priority * 10.0 - commitment_candidate.size
        return commitment_candidate, score
    if exploration_candidate:
        return exploration_candidate, exploration_value
    return None, 0.0


def evaluate_project(project_dir: Path) -> EvaluationResult:
    contract, budget, thresholds, extras = parse_intent(project_dir)
    all_tasks, pending_tasks = parse_plan(project_dir)
    graph = parse_graph_state(project_dir)
    run_state = parse_run_state(project_dir)
    promoted_story_ids = parse_promoted_story_ids(project_dir)
    missing_environment_variables = parse_missing_environment_variables(project_dir)

    contract_utility = contract.utility()
    baseline_floor_satisfied = contract_utility >= thresholds.contract
    threshold = divergence_threshold(contract_utility, thresholds)
    weights = ScoringWeights.for_stage(contract_utility)
    original_spec_complete = not any(
        task for task in all_tasks if task.track == "commitment" and task.status.lower() != "done"
    )

    # Treat any opportunity that has been evaluated (active, below_threshold, blocked, etc.)
    # as part of the scored frontier. Only skip opportunities with status "retired" or "promoted".
    _skip_statuses = {"retired", "promoted"}
    _evaluated_opportunities = [
        opp for opp in graph.opportunities if opp.status not in _skip_statuses
    ]
    opportunity_confidence = {
        opportunity.opportunity_id: _resolved_opportunity_confidence(opportunity)
        for opportunity in _evaluated_opportunities
    }
    scored_opportunities = {
        opportunity.opportunity_id: opportunity_value(
            expected_value=opportunity.expected_value,
            confidence=opportunity_confidence[opportunity.opportunity_id],
            relevance=opportunity.relevance,
            impact=opportunity.impact,
            weights=weights,
        )
        for opportunity in _evaluated_opportunities
    }
    positive_scored_opportunities = {
        opportunity_id: value
        for opportunity_id, value in scored_opportunities.items()
        if value > 0.0
    }
    real_opportunity_pressure = max(positive_scored_opportunities.values(), default=0.0)
    discovery_debt_pressure = _discovery_debt_pressure(
        graph,
        pending_tasks,
        original_spec_complete=original_spec_complete,
        has_active_frontier=bool(scored_opportunities),
        has_positive_opportunity=bool(positive_scored_opportunities),
        exploration_budget=budget.exploration,
        graph_max_nodes=extras["graph_max_nodes"],
        remaining_graph_value_threshold=extras["remaining_graph_value_threshold"],
    )
    remaining_graph_value = sum(positive_scored_opportunities.values()) + discovery_debt_pressure
    opportunity_pressure = max(real_opportunity_pressure, discovery_debt_pressure)
    top_opportunity_id = ""
    top_opportunity_value = 0.0
    top_opportunity_confidence = 0.0
    opportunity_pressure_source = "none"
    if positive_scored_opportunities:
        top_opportunity_id, top_opportunity_value = max(positive_scored_opportunities.items(), key=lambda item: item[1])
        top_opportunity_confidence = opportunity_confidence.get(top_opportunity_id, 0.0)
        opportunity_pressure_source = "active_opportunity"
    elif scored_opportunities and discovery_debt_pressure > 0.0:
        top_opp = max(
            (opp for opp in graph.opportunities if opp.status == "active"),
            key=lambda opp: (
                opp.expected_value,
                opp.confidence,
                opp.relevance,
                opp.impact,
                opp.opportunity_id,
            ),
        )
        top_opportunity_id = top_opp.opportunity_id
        top_opportunity_value = discovery_debt_pressure
        top_opportunity_confidence = opportunity_confidence.get(top_opp.opportunity_id, 0.0)
        opportunity_pressure_source = "under_scored_active_opportunity"
    if discovery_debt_pressure > top_opportunity_value and not scored_opportunities:
        top_opportunity_id = "graph:discovery-debt"
        top_opportunity_value = discovery_debt_pressure
        top_opportunity_confidence = 1.0
        opportunity_pressure_source = "discovery_debt"

    next_task, next_task_score = _choose_next_task(
        pending_tasks,
        contract_utility=contract_utility,
        baseline_floor_satisfied=baseline_floor_satisfied,
        threshold=threshold,
        exploration_budget=budget.exploration,
        promoted_story_ids=promoted_story_ids,
        scored_opportunities=scored_opportunities,
    )

    prior_node_count = max(0, graph.node_count - graph.new_nodes)
    prior_edge_count = max(0, graph.edge_count - graph.new_edges)
    graph_delta = (graph.new_nodes + graph.new_edges) / (prior_node_count + prior_edge_count + 1)

    stable_candidate = original_spec_complete and opportunity_pressure <= threshold and remaining_graph_value <= extras["remaining_graph_value_threshold"]

    # Stability counter should not reset due to graph housekeeping (retiring blocked
    # opportunities, pruning stale nodes). Only genuinely new actionable opportunities
    # above the divergence threshold should break stability. If the graph delta is
    # entirely from housekeeping (no new opportunities above threshold), preserve the
    # previous stable_candidate status.
    if not stable_candidate and graph_delta > 0 and real_opportunity_pressure <= threshold:
        # Graph changed but no opportunity above threshold — this is housekeeping, not real instability
        stable_candidate = True

    stable_loops = _count_stable_loops(project_dir, iteration=run_state.iteration, stable_candidate=stable_candidate)
    stable_loops_required = int(extras["stable_iterations_required"])
    pending_exploration_count = len([task for task in pending_tasks if task.track == "exploration"])

    done_blockers: list[str] = []
    if not baseline_floor_satisfied:
        done_blockers.append("baseline_contract_below_threshold")
    if not original_spec_complete:
        done_blockers.append("commitment_tasks_remaining")
    # Only block for underexplored frontier if there are no evaluated opportunities at all.
    # If opportunities exist (even below threshold), the frontier has been explored.
    if discovery_debt_pressure > 0.0 and not scored_opportunities and (pending_exploration_count > 0 or graph.observations):
        done_blockers.append("graph_frontier_underexplored")
    if opportunity_pressure > threshold:
        done_blockers.append("top_opportunity_above_threshold")
    if remaining_graph_value > extras["remaining_graph_value_threshold"]:
        done_blockers.append("remaining_graph_value_above_threshold")
    if stable_loops < stable_loops_required:
        done_blockers.append("stability_window_not_met")
    if missing_environment_variables:
        done_blockers.append("missing_environment_configuration")

    done = not done_blockers
    return EvaluationResult(
        contract_utility=contract_utility,
        divergence_threshold=threshold,
        opportunity_pressure=opportunity_pressure,
        real_opportunity_pressure=real_opportunity_pressure,
        discovery_debt_pressure=discovery_debt_pressure,
        opportunity_pressure_source=opportunity_pressure_source,
        remaining_graph_value=remaining_graph_value,
        top_opportunity_id=top_opportunity_id,
        top_opportunity_value=top_opportunity_value,
        top_opportunity_confidence=top_opportunity_confidence,
        next_task_id=next_task.task_id if next_task else "",
        next_task_track=next_task.track if next_task else "",
        next_task_priority=next_task.priority if next_task else 0.0,
        next_task_size=next_task.size if next_task else 0.0,
        graph_delta=graph_delta,
        baseline_floor_satisfied=baseline_floor_satisfied,
        original_spec_complete=original_spec_complete,
        stable_candidate=stable_candidate,
        stable_loops=stable_loops,
        stable_loops_required=stable_loops_required,
        missing_environment_variables=tuple(missing_environment_variables),
        done=done,
        done_blockers=tuple(done_blockers),
    )


def render_evaluator_markdown(result: EvaluationResult) -> str:
    blockers = "\n".join(f"- {blocker}" for blocker in result.done_blockers) or "- none"
    missing_env = "\n".join(f"- `{name}`" for name in result.missing_environment_variables) or "- (none)"
    return (
        "# Evaluator\n\n"
        "## Summary\n"
        f"- Contract utility: {result.contract_utility:.3f}\n"
        f"- Divergence threshold: {result.divergence_threshold:.3f}\n"
        f"- Baseline floor satisfied: {'true' if result.baseline_floor_satisfied else 'false'}\n"
        f"- Original spec complete: {'true' if result.original_spec_complete else 'false'}\n"
        f"- Done: {'true' if result.done else 'false'}\n\n"
        "## Graph\n"
        f"- Opportunity pressure: {result.opportunity_pressure:.3f}\n"
        f"- Real opportunity pressure: {result.real_opportunity_pressure:.3f}\n"
        f"- Discovery debt pressure: {result.discovery_debt_pressure:.3f}\n"
        f"- Opportunity pressure source: {result.opportunity_pressure_source}\n"
        f"- Remaining graph value: {result.remaining_graph_value:.3f}\n"
        f"- Top opportunity: `{result.top_opportunity_id}`\n"
        f"- Top opportunity value: {result.top_opportunity_value:.3f}\n"
        f"- Top opportunity confidence: {result.top_opportunity_confidence:.3f}\n"
        f"- Graph delta: {result.graph_delta:.3f}\n\n"
        "## Recommendation\n"
        f"- Next task: `{result.next_task_id}`\n"
        f"- Next task track: {result.next_task_track}\n"
        f"- Next task priority: {result.next_task_priority:.0f}\n"
        f"- Next task size: {result.next_task_size:.0f}\n\n"
        "## Stability\n"
        f"- Stable candidate: {'true' if result.stable_candidate else 'false'}\n"
        f"- Stable loops: {result.stable_loops}\n"
        f"- Stable loops required: {result.stable_loops_required}\n\n"
        "## Environment\n"
        f"{missing_env}\n\n"
        "## Blockers\n"
        f"{blockers}\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Ralph state")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    result = evaluate_project(project_dir)
    output = render_evaluator_markdown(result)
    evaluator_path = project_dir / ".ralph" / "evaluator.md"
    evaluator_path.write_text(output)
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
