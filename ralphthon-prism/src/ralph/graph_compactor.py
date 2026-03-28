from __future__ import annotations

import argparse
import re
from pathlib import Path

from .evaluator import parse_intent
from .harness import opportunity_value
from .markdown_utils import read_file, extract_section, bullet_lines, is_none_marker, replace_section
from .models import (
    ScoringWeights,
    DORMANT_POOL_CAP,
    DORMANT_COOLDOWN_LOOPS,
    DORMANT_REEVAL_PERIODIC_LOOPS,
    DORMANT_REEVAL_UTILITY_DELTA,
    LESSON_BUDGET,
    LESSON_TTL,
)


def _section(text: str, heading: str) -> str:
    return extract_section(text, heading).strip("\n")


def _scored_opportunity_lines(lines: list[str], weights: ScoringWeights | None = None) -> list[tuple[str, float]]:
    if weights is None:
        weights = ScoringWeights()
    scored: list[tuple[str, float]] = []
    for line in lines:
        if is_none_marker(line):
            continue
        opportunity_id_match = re.search(r"`([^`]+)`", line)
        if not opportunity_id_match:
            continue

        def inline_float(name: str) -> float:
            match = re.search(rf"{name}=(-?\d+(?:\.\d+)?)", line)
            return float(match.group(1)) if match else 0.0

        scored.append(
            (
                line,
                opportunity_value(
                    expected_value=inline_float("expected_value"),
                    confidence=inline_float("confidence"),
                    relevance=inline_float("relevance"),
                    impact=inline_float("impact"),
                    weights=weights,
                ),
            )
        )
    return sorted(scored, key=lambda item: item[1], reverse=True)


def _summary_line(summary_id: str, prefix: str, lines: list[str]) -> str:
    merged_ids = ", ".join(
        match.group(1)
        for line in lines[:8]
        for match in [re.search(r"`([^`]+)`", line)]
        if match
    )
    suffix = "..." if len(lines) > 8 else ""
    return f"- `{summary_id}` | notes={prefix}: {merged_ids}{suffix}"


def _compact_section(
    lines: list[str],
    budget: int,
    *,
    summary_id: str,
    summary_prefix: str,
    prefer_summary_when_tight: bool = False,
) -> list[str]:
    if budget <= 0 or not lines:
        return []
    if len(lines) <= budget:
        return lines
    if budget == 1:
        if prefer_summary_when_tight:
            return [_summary_line(summary_id, summary_prefix, lines)]
        return [lines[0]]

    kept = lines[: budget - 1]
    dropped = lines[budget - 1 :]
    kept.append(_summary_line(summary_id, summary_prefix, dropped))
    return kept


def _retention_score(line: str) -> float:
    """Score a dormant opportunity for retention: 0.6*relevance + 0.4*impact."""
    def _inline(name: str) -> float:
        match = re.search(rf"{name}=(-?\d+(?:\.\d+)?)", line)
        return float(match.group(1)) if match else 0.0
    return 0.6 * _inline("relevance") + 0.4 * _inline("impact")


def _dormant_since(line: str) -> int:
    match = re.search(r"dormant_since=(\d+)", line)
    return int(match.group(1)) if match else 0


def _cooldown_until(line: str) -> int:
    match = re.search(r"cooldown_until=(\d+)", line)
    return int(match.group(1)) if match else 0


def _add_dormant_metadata(line: str, iteration: int) -> str:
    """Append dormant tracking fields to an opportunity line."""
    clean = re.sub(r"\|\s*dormant_since=\d+", "", line)
    clean = re.sub(r"\|\s*cooldown_until=\d+", "", clean).rstrip()
    cooldown = iteration + DORMANT_COOLDOWN_LOOPS
    return f"{clean} | dormant_since={iteration} | cooldown_until={cooldown}"


def reactivate_dormant_opportunities(
    dormant_lines: list[str],
    active_lines: list[str],
    *,
    iteration: int,
    opportunity_cap: int,
    contract_utility: float,
    previous_contract_utility: float,
) -> tuple[list[str], list[str]]:
    """Resurface dormant opportunities whose cooldown has expired.

    An opportunity is eligible for reactivation when:
    1. Its cooldown_until <= current iteration (cooldown expired), AND
    2. Either:
       a. The iteration is a periodic re-evaluation point (every DORMANT_REEVAL_PERIODIC_LOOPS), OR
       b. Contract utility has shifted by more than DORMANT_REEVAL_UTILITY_DELTA since last check.

    Reactivated opportunities are moved back to Active Opportunities (up to cap).
    Returns (updated_dormant, reactivated_lines).
    """
    if not dormant_lines:
        return dormant_lines, []

    available_slots = max(0, opportunity_cap - len(active_lines))
    if available_slots == 0:
        return dormant_lines, []

    utility_shifted = abs(contract_utility - previous_contract_utility) >= DORMANT_REEVAL_UTILITY_DELTA
    periodic_check = iteration > 0 and iteration % DORMANT_REEVAL_PERIODIC_LOOPS == 0

    if not utility_shifted and not periodic_check:
        return dormant_lines, []

    eligible: list[tuple[str, float]] = []
    still_dormant: list[str] = []

    for line in dormant_lines:
        cooldown = _cooldown_until(line)
        if cooldown <= iteration:
            eligible.append((line, _retention_score(line)))
        else:
            still_dormant.append(line)

    eligible.sort(key=lambda item: item[1], reverse=True)
    reactivated: list[str] = []
    for line, _ in eligible[:available_slots]:
        # Strip dormant metadata before returning to active pool
        clean = re.sub(r"\s*\|\s*dormant_since=\d+", "", line)
        clean = re.sub(r"\s*\|\s*cooldown_until=\d+", "", clean).rstrip()
        reactivated.append(clean)
    # Remaining eligible items that didn't get a slot stay dormant
    for line, _ in eligible[available_slots:]:
        still_dormant.append(line)

    return still_dormant, reactivated


def compact_dormant_pool(
    dormant_lines: list[str],
    demoted_lines: list[str],
    iteration: int,
) -> list[str]:
    """Merge newly demoted opportunities into the dormant pool, enforce cap."""
    pool = list(dormant_lines)
    for line in demoted_lines:
        pool.append(_add_dormant_metadata(line, iteration))
    pool.sort(key=_retention_score, reverse=True)
    return pool[:DORMANT_POOL_CAP]


def create_lesson(
    lesson_id: str,
    *,
    source_iteration: int,
    severity: str = "medium",
    scope: str = "",
    notes: str = "",
) -> str:
    """Create a new lesson line with proper TTL based on severity.

    Severity determines TTL: high=12, medium=6, low=3 loops.
    Format matches what compact_lessons() expects for decay.
    """
    severity = severity.lower() if severity.lower() in LESSON_TTL else "medium"
    ttl = LESSON_TTL[severity]
    parts = [
        f"- `lesson:{lesson_id}`",
        f"source=loop-{source_iteration}",
        f"severity={severity}",
    ]
    if scope:
        parts.append(f"scope={scope}")
    parts.append(f"ttl={ttl}")
    if notes:
        parts.append(f"notes={notes}")
    return " | ".join(parts)


def compact_lessons(lesson_lines: list[str]) -> list[str]:
    """Decrement TTL on lessons and remove expired ones. Enforce budget cap."""
    surviving: list[str] = []
    for line in lesson_lines:
        if is_none_marker(line):
            continue
        ttl_match = re.search(r"ttl=(\d+)", line)
        if not ttl_match:
            surviving.append(line)
            continue
        new_ttl = int(ttl_match.group(1)) - 1
        if new_ttl <= 0:
            continue
        updated = re.sub(r"ttl=\d+", f"ttl={new_ttl}", line)
        surviving.append(updated)

    if len(surviving) <= LESSON_BUDGET:
        return surviving

    severity_order = {"high": 0, "medium": 1, "low": 2}

    def _lesson_sort_key(line: str) -> tuple[int, int]:
        sev_match = re.search(r"severity=(\w+)", line)
        sev = sev_match.group(1) if sev_match else "medium"
        src_match = re.search(r"source=loop-(\d+)", line)
        src = int(src_match.group(1)) if src_match else 0
        return (severity_order.get(sev, 1), -src)

    surviving.sort(key=_lesson_sort_key)
    return surviving[:LESSON_BUDGET]


def compact_graph(project_dir: Path) -> None:
    graph_path = project_dir / ".ralph" / "graph.md"
    text = read_file(graph_path)
    if not text:
        return
    run_state_text = read_file(project_dir / ".ralph" / "run-state.md")
    top_opportunity = re.search(r"^- Top opportunity:[ \t]*`?([^`\n]*)`?[ \t]*$", run_state_text, re.MULTILINE)
    pinned_opportunity_id = top_opportunity.group(1).strip() if top_opportunity else ""
    if pinned_opportunity_id.lower() in {"", "none", "(none)"}:
        pinned_opportunity_id = ""

    _, _, _, extras = parse_intent(project_dir)
    max_nodes = int(extras.get("graph_max_nodes", 20.0))
    max_edges = int(extras.get("graph_max_edges", 30.0))
    opportunity_cap = int(extras.get("active_opportunity_cap", 5.0))

    goals = [line for line in bullet_lines(_section(text, "## Goals")) if not is_none_marker(line)]
    if not goals:
        goals = ["- `goal:baseline` | notes=Deliver the first working baseline slice"]
    constraints = [line for line in bullet_lines(_section(text, "## Constraints")) if not is_none_marker(line)]
    observations = [line for line in bullet_lines(_section(text, "## Observations")) if not is_none_marker(line)]
    scored_opportunities = _scored_opportunity_lines(bullet_lines(_section(text, "## Active Opportunities")))
    opportunities = [line for line, _ in scored_opportunities[:opportunity_cap]]
    if pinned_opportunity_id and all(f"`{pinned_opportunity_id}`" not in line for line in opportunities):
        pinned_line = next((line for line, _ in scored_opportunities if f"`{pinned_opportunity_id}`" in line), "")
        if pinned_line:
            opportunities = ([pinned_line] + opportunities)[:opportunity_cap]
    promoted = [line for line in bullet_lines(_section(text, "## Promoted Opportunities")) if not is_none_marker(line)]

    # --- Hsp90 Dormant Pool ---
    iteration_match = re.search(r"- Iteration:\s*(\d+)", run_state_text)
    current_iteration = int(iteration_match.group(1)) if iteration_match else 0
    existing_dormant = [line for line in bullet_lines(_section(text, "## Dormant Opportunities")) if not is_none_marker(line)]

    # Step 1: Reactivate eligible dormant opportunities before compaction
    contract = parse_intent(project_dir)[0]
    current_utility = contract.utility()
    prev_utility_match = re.search(r"- Contract utility:\s*(-?\d+(?:\.\d+)?)", run_state_text)
    previous_utility = float(prev_utility_match.group(1)) if prev_utility_match else current_utility

    existing_dormant, reactivated = reactivate_dormant_opportunities(
        existing_dormant,
        opportunities,
        iteration=current_iteration,
        opportunity_cap=opportunity_cap,
        contract_utility=current_utility,
        previous_contract_utility=previous_utility,
    )
    if reactivated:
        opportunities.extend(reactivated)
        # Re-score and re-cap after reactivation
        scored_opportunities = _scored_opportunity_lines(opportunities)
        opportunities = [line for line, _ in scored_opportunities[:opportunity_cap]]

    # Step 2: Demote excess opportunities into dormant pool
    demoted_lines = [line for line, _ in scored_opportunities[opportunity_cap:]] if len(scored_opportunities) > opportunity_cap else []
    dormant_pool = compact_dormant_pool(existing_dormant, demoted_lines, current_iteration)

    # --- CRISPR Lessons: decrement TTL and enforce budget ---
    existing_lessons = [line for line in bullet_lines(_section(text, "## Lessons")) if not is_none_marker(line)]
    compacted_lessons = compact_lessons(existing_lessons)

    remaining_budget = max(0, max_nodes)
    minimums = {
        "goals": 1 if goals else 0,
        "opportunities": 1 if opportunities else 0,
        "constraints": 1 if constraints else 0,
        "observations": 0,
    }

    def allocate_budget(section_name: str, section_lines: list[str], later_sections: list[str]) -> int:
        nonlocal remaining_budget
        if remaining_budget <= 0 or not section_lines:
            return 0
        reserved_for_later = sum(minimums[name] for name in later_sections)
        budget = max(minimums[section_name], remaining_budget - reserved_for_later)
        budget = min(len(section_lines), max(0, budget))
        remaining_budget -= budget
        return budget

    goal_budget = allocate_budget("goals", goals, ["opportunities", "constraints", "observations"])
    goals = _compact_section(
        goals,
        goal_budget,
        summary_id="goal:summary",
        summary_prefix="Merged lower-priority goals",
    )

    opportunity_budget = allocate_budget("opportunities", opportunities, ["constraints", "observations"])
    opportunities = opportunities[:opportunity_budget]

    constraint_budget = allocate_budget("constraints", constraints, ["observations"])
    constraints = _compact_section(
        constraints,
        constraint_budget,
        summary_id="constraint:summary",
        summary_prefix="Merged lower-priority constraints",
        prefer_summary_when_tight=True,
    )

    observation_budget = allocate_budget("observations", observations, [])
    kept_observations = _compact_section(
        observations,
        observation_budget,
        summary_id="obs:summary",
        summary_prefix="Merged lower-priority observations",
        prefer_summary_when_tight=True,
    )

    kept_node_ids: set[str] = set()
    for section in (goals, constraints, kept_observations, opportunities):
        for line in section:
            match = re.search(r"`([^`]+)`", line)
            if match:
                kept_node_ids.add(match.group(1).strip())

    kept_edges: list[str] = []
    for line in bullet_lines(_section(text, "## Edges")):
        if is_none_marker(line):
            continue
        match = re.match(r"- `([^`]+)` -> `([^`]+)` \| relation=([^\n]+)", line)
        if not match:
            continue
        if match.group(1).strip() in kept_node_ids and match.group(2).strip() in kept_node_ids:
            kept_edges.append(line)
        if len(kept_edges) >= max_edges:
            break

    snapshot = _section(text, "## Iteration Snapshot")
    summary = f"compacted to <= {max_nodes} nodes, <= {max_edges} edges, <= {opportunity_cap} active opportunities"
    if "- Graph delta summary:" in snapshot and "compacted to <=" not in snapshot:
        snapshot = re.sub(r"- Graph delta summary:\s*(.*)", rf"- Graph delta summary: \1; {summary}", snapshot)

    updated = text
    updated = replace_section(updated, "## Iteration Snapshot", snapshot)
    updated = replace_section(updated, "## Goals", "\n".join(goals or ["- `goal:baseline` | notes=Deliver the first working baseline slice"]))
    updated = replace_section(updated, "## Constraints", "\n".join(constraints or ["- (none)"]))
    updated = replace_section(updated, "## Observations", "\n".join(kept_observations or ["- (none)"]))
    updated = replace_section(updated, "## Active Opportunities", "\n".join(opportunities or ["- (none)"]))
    updated = replace_section(updated, "## Promoted Opportunities", "\n".join(promoted or ["- (none)"]))
    updated = replace_section(updated, "## Dormant Opportunities", "\n".join(dormant_pool or ["- (none)"]))
    updated = replace_section(updated, "## Lessons", "\n".join(compacted_lessons or ["- (none)"]))
    updated = replace_section(updated, "## Edges", "\n".join(kept_edges or ["- (none)"]))
    graph_path.write_text(updated.rstrip() + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Compact Ralph graph state")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()
    compact_graph(Path(args.project_dir).resolve())
    print(f"Compacted Ralph graph in {Path(args.project_dir).resolve() / '.ralph' / 'graph.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
