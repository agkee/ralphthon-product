from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from .markdown_utils import (
    bullet_lines,
    extract_section,
    is_none_marker,
    is_placeholder_identifier,
    read_file,
    text_after,
)


@dataclass(frozen=True)
class ValidationIssue:
    path: Path
    message: str


REQUIRED_INTENT_HEADINGS = (
    "# Intent",
    "## Summary",
    "## Source Inputs",
    "## Original Spec Floor",
    "## Required Criteria",
    "## Anti-Goals",
    "## Budget",
    "## Thresholds",
)

REQUIRED_PLAN_HEADINGS = (
    "# Plan",
    "## Commitment Task Pool",
    "## Exploration Task Pool",
    "## Reprioritization Notes",
)

REQUIRED_ENVIRONMENT_HEADINGS = (
    "# Environment",
    "## Sources",
    "## Available Variables",
    "## Inferred Required Variables",
    "## Missing Variables",
    "## Notes",
)

REQUIRED_REQUIREMENTS_HEADINGS = (
    "# Requirements",
    "## Sources",
    "## Product Summary",
    "## Product Goals",
    "## Non-Goals",
    "## Product Principles",
    "## UX and Interface Notes",
    "## Information Architecture",
    "## Non-Functional Requirements",
    "## AI System Notes",
    "## Functional Requirements",
    "## Notes",
)

REQUIRED_GRAPH_HEADINGS = (
    "# Graph",
    "## Iteration Snapshot",
    "## Goals",
    "## Constraints",
    "## Observations",
    "## Active Opportunities",
    "## Promoted Opportunities",
    "## Dormant Opportunities",
    "## Lessons",
    "## Edges",
)

REQUIRED_RUN_STATE_HEADINGS = (
    "# Run State",
    "## Current",
    "## Metrics",
    "## Decisions",
    "## Verification",
    "## Completion",
    "## Iteration Delta",
)

PLACEHOLDER_IDENTIFIERS = {
    "story-id",
    "exploration-id",
    "opp-id",
    "opp:id",
    "constraint:id",
    "obs:id",
    "explore:watch-opportunity",
    "opp:watchlist",
}

GRAPH_NUMERIC_FIELDS = (
    "relevance",
    "impact",
    "expected_value",
    "confidence",
)

INTENT_NUMERIC_FIELDS = (
    "Contract threshold",
    # Divergence base and alignment factor are derived from budget + graph threshold.
    # They are optional in intent.md — if absent, evaluator computes them.
    "Stable iterations required",
    "Remaining graph value threshold",
    "Graph max nodes",
    "Graph max edges",
    "Active opportunity cap",
    "Story max size",
)

RUN_STATE_NUMERIC_FIELDS = (
    "Contract utility",
    "Opportunity pressure",
    "Remaining graph value",
    "Divergence threshold",
    "Stable loops",
    "New graph nodes",
    "New graph edges",
    "Graph delta",
)



def _validate_required_headings(path: Path, text: str, headings: tuple[str, ...]) -> list[ValidationIssue]:
    return [
        ValidationIssue(path, f"missing heading: {heading}")
        for heading in headings
        if heading not in text
    ]


def _extract_number(label: str, text: str) -> float | None:
    match = re.search(rf"- {re.escape(label)}:\s*(-?\d+(?:\.\d+)?)", text)
    return float(match.group(1)) if match else None



def _normalize_reference_value(value: str, prefixes: tuple[str, ...]) -> str:
    cleaned = value.strip()
    if not cleaned:
        return ""
    code_match = re.search(r"`([^`]+)`", cleaned)
    if code_match:
        cleaned = code_match.group(1).strip()
    token_match = re.search(rf"((?:{'|'.join(re.escape(prefix) for prefix in prefixes)}):[A-Za-z0-9_-]+)", cleaned)
    if token_match:
        return token_match.group(1).strip()
    return re.sub(r"\s*\(.*$", "", cleaned).strip("` ").strip()


def _validate_range(
    path: Path,
    label: str,
    value: float | None,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> list[ValidationIssue]:
    if value is None:
        return []
    issues: list[ValidationIssue] = []
    if minimum is not None and value < minimum:
        issues.append(ValidationIssue(path, f"`{label}` must be >= {minimum}"))
    if maximum is not None and value > maximum:
        issues.append(ValidationIssue(path, f"`{label}` must be <= {maximum}"))
    return issues



def _extract_task_lines(section_text: str) -> list[str]:
    return [line for line in bullet_lines(section_text) if line.startswith("- [")]


def _extract_task_ids(text: str, heading: str) -> set[str]:
    ids: set[str] = set()
    for line in _extract_task_lines(extract_section(text, heading)):
        match = re.search(r"`([^`]+)`", line)
        if match:
            ids.add(match.group(1).strip())
    return ids


def _extract_incomplete_task_ids(text: str, heading: str) -> set[str]:
    ids: set[str] = set()
    for line in _extract_task_lines(extract_section(text, heading)):
        if line.startswith("- [x]"):
            continue
        match = re.search(r"`([^`]+)`", line)
        if match:
            ids.add(match.group(1).strip())
    return ids


def _extract_graph_ids(text: str, heading: str) -> set[str]:
    ids: set[str] = set()
    for line in bullet_lines(extract_section(text, heading)):
        if is_none_marker(line):
            continue
        match = re.search(r"`([^`]+)`", line)
        if match:
            ids.add(match.group(1).strip())
    return ids


def _validate_intent(path: Path) -> list[ValidationIssue]:
    text = read_file(path)
    if not text:
        return [ValidationIssue(path, "file is missing or empty")]

    issues = _validate_required_headings(path, text, REQUIRED_INTENT_HEADINGS)

    for label in (
        "- Project:",
        "- User outcome:",
        "- PRD or spec files:",
        "- Repository signals:",
        "- Missing context:",
        "- Non-negotiable outcomes:",
        "- Explicit scope floor:",
        "- Commitment budget:",
        "- Exploration budget:",
    ):
        if label not in text:
            issues.append(ValidationIssue(path, f"missing field `{label}`"))

    criteria_lines = _extract_task_lines(extract_section(text, "## Required Criteria"))
    if not criteria_lines:
        criteria_lines = [line for line in bullet_lines(extract_section(text, "## Required Criteria")) if line.startswith("- [")]
    if not criteria_lines:
        issues.append(ValidationIssue(path, "Required Criteria must contain at least one checklist item"))
    elif len(criteria_lines) < 4:
        issues.append(ValidationIssue(path, "Required Criteria should contain at least four criteria for honest contract scoring"))
    for line in criteria_lines:
        weight_match = re.search(r"weight=(-?\d+(?:\.\d+)?)", line)
        score_match = re.search(r"current_score=(-?\d+(?:\.\d+)?)", line)
        if not weight_match or not score_match:
            issues.append(ValidationIssue(path, "Required Criteria items must include `weight=` and `current_score=`"))
            continue
        issues.extend(_validate_range(path, "criterion weight", float(weight_match.group(1)), minimum=0.0, maximum=1.0))
        issues.extend(_validate_range(path, "criterion current_score", float(score_match.group(1)), minimum=0.0, maximum=1.0))

    for field in INTENT_NUMERIC_FIELDS:
        if _extract_number(field, text) is None:
            issues.append(ValidationIssue(path, f"missing numeric field `{field}`"))
    for field in ("Commitment budget", "Exploration budget", "Stable iterations required", "Graph max nodes", "Graph max edges", "Active opportunity cap", "Story max size"):
        issues.extend(_validate_range(path, field, _extract_number(field, text), minimum=0.0))
    for field in ("Contract threshold",):
        issues.extend(_validate_range(path, field, _extract_number(field, text), minimum=0.0, maximum=1.0))
    # Divergence base and alignment factor are optional (derived if absent)
    for field in ("Divergence base", "Divergence alignment factor"):
        value = _extract_number(field, text)
        if value is not None:
            issues.extend(_validate_range(path, field, value, minimum=0.0, maximum=1.0))
    issues.extend(_validate_range(path, "Remaining graph value threshold", _extract_number("Remaining graph value threshold", text), minimum=0.0))
    return issues


def _validate_plan(path: Path) -> list[ValidationIssue]:
    text = read_file(path)
    if not text:
        return [ValidationIssue(path, "file is missing or empty")]

    issues = _validate_required_headings(path, text, REQUIRED_PLAN_HEADINGS)

    commitment_lines = _extract_task_lines(extract_section(text, "## Commitment Task Pool"))
    if not commitment_lines:
        issues.append(ValidationIssue(path, "Commitment Task Pool must contain at least one story"))
    for heading in ("## Commitment Task Pool", "## Exploration Task Pool"):
        section_body = extract_section(text, heading)
        lines = _extract_task_lines(section_body)
        bullets = bullet_lines(section_body)
        if heading == "## Exploration Task Pool" and not lines and not any(is_none_marker(line) for line in bullets):
            issues.append(ValidationIssue(path, "Exploration Task Pool must contain tasks or `- (none)`"))
        for line in lines:
            task_id_match = re.search(r"`([^`]+)`", line)
            if not task_id_match:
                issues.append(ValidationIssue(path, f"{heading} contains malformed story line"))
                continue
            task_id = task_id_match.group(1).strip()
            if is_placeholder_identifier(task_id):
                issues.append(ValidationIssue(path, f"{heading} contains placeholder story `{task_id}`"))
            if "priority=" not in line or "size=" not in line:
                issues.append(ValidationIssue(path, f"{heading} stories must include `priority=` and `size=`"))
            if heading == "## Commitment Task Pool":
                for field in ("title=", "outcome=", "acceptance=", "source=", "test_plan="):
                    if field not in line:
                        issues.append(ValidationIssue(path, f"Commitment Task Pool stories must include `{field}`"))
            if heading == "## Exploration Task Pool":
                if "title=" not in line and "rationale=" not in line:
                    issues.append(ValidationIssue(path, "Exploration Task Pool stories should include `title=` or `rationale=`"))
                for field in ("acceptance=", "source=", "test_plan="):
                    if field not in line:
                        issues.append(ValidationIssue(path, f"Exploration Task Pool stories must include `{field}`"))
            priority_match = re.search(r"priority=(-?\d+(?:\.\d+)?)", line)
            size_match = re.search(r"size=(-?\d+(?:\.\d+)?)", line)
            if priority_match:
                issues.extend(_validate_range(path, "story priority", float(priority_match.group(1)), minimum=0.0))
            if size_match:
                issues.extend(_validate_range(path, "story size", float(size_match.group(1)), minimum=0.0))
            skill_match = re.search(r"skill=([^|]+)", line)
            kind_match = re.search(r"kind=([^|]+)", line)
            if skill_match and not kind_match:
                issues.append(ValidationIssue(path, "Stories with `skill=` must also include `kind=`"))
            if kind_match and not kind_match.group(1).strip():
                issues.append(ValidationIssue(path, "Story `kind=` must not be empty"))
            if skill_match:
                skill_name = skill_match.group(1).strip()
                if not re.fullmatch(r"[A-Za-z0-9_-]+", skill_name):
                    issues.append(ValidationIssue(path, f"Story skill `{skill_name}` must be a simple identifier"))
                skill_file = path.parent / "skills" / skill_name / "SKILL.md"
                if not skill_file.exists():
                    issues.append(ValidationIssue(path, f"Story skill `{skill_name}` is missing `{skill_file.relative_to(path.parent.parent)}`"))
    notes = extract_section(text, "## Reprioritization Notes")
    for label in ("- Last reprioritized iteration:", "- Why the current top tasks are on top:"):
        if label not in notes:
            issues.append(ValidationIssue(path, f"Reprioritization Notes missing line `{label}`"))
    return issues


def _validate_environment(path: Path) -> list[ValidationIssue]:
    if not path.exists():
        return []

    text = read_file(path)
    if not text:
        return [ValidationIssue(path, "file is missing or empty")]

    issues = _validate_required_headings(path, text, REQUIRED_ENVIRONMENT_HEADINGS)
    sources = extract_section(text, "## Sources")
    for label in (
        "- Loaded env files:",
        "- Inventory generated from:",
        "- Generated at:",
        "- Secret values stored in Ralph state:",
    ):
        if label not in sources:
            issues.append(ValidationIssue(path, f"Sources missing line `{label}`"))
    if "- Secret values stored in Ralph state: no" not in sources:
        issues.append(ValidationIssue(path, "environment state must record `- Secret values stored in Ralph state: no`"))

    for heading in ("## Available Variables", "## Inferred Required Variables", "## Missing Variables"):
        body = extract_section(text, heading)
        lines = bullet_lines(body)
        if not lines:
            issues.append(ValidationIssue(path, f"{heading} must contain variable bullets or `- (none)`"))
            continue
        if any(is_none_marker(line) for line in lines):
            continue
        for line in lines:
            match = re.search(r"`([^`]+)`", line)
            if not match:
                issues.append(ValidationIssue(path, f"{heading} contains malformed variable entry"))
                continue
            env_name = match.group(1).strip()
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", env_name):
                issues.append(ValidationIssue(path, f"{heading} contains invalid variable name `{env_name}`"))
            stripped = re.sub(r"\|\s*(source|required_by|status|notes)=[^|]*", "", line)
            if "=" in stripped:
                issues.append(ValidationIssue(path, "environment inventory must not store secret values"))
                break
    return issues


def _validate_requirements(path: Path) -> list[ValidationIssue]:
    if not path.exists():
        return []

    text = read_file(path)
    if not text:
        return [ValidationIssue(path, "file is missing or empty")]

    issues = _validate_required_headings(path, text, REQUIRED_REQUIREMENTS_HEADINGS)
    sources = extract_section(text, "## Sources")
    for label in ("- PRD or spec files scanned:", "- Extraction rule:"):
        if label not in sources:
            issues.append(ValidationIssue(path, f"Sources missing line `{label}`"))

    for heading in (
        "## Product Summary",
        "## Product Goals",
        "## Non-Goals",
        "## Product Principles",
        "## UX and Interface Notes",
        "## Information Architecture",
        "## Non-Functional Requirements",
        "## AI System Notes",
    ):
        lines = bullet_lines(extract_section(text, heading))
        if not lines:
            issues.append(ValidationIssue(path, f"{heading} must contain bullets or `- (none)`"))

    fr_lines = bullet_lines(extract_section(text, "## Functional Requirements"))
    if not fr_lines:
        issues.append(ValidationIssue(path, "Functional Requirements must contain bullets or `- (none)`"))
    elif not any(is_none_marker(line) for line in fr_lines):
        for line in fr_lines:
            if not re.match(r"- `FR-[^`]+` \| title=[^|]+ \| summary=[^|]+ \| source=[^\n]+", line):
                issues.append(ValidationIssue(path, "Functional Requirements contains malformed FR entry"))
    return issues


def _validate_graph(path: Path) -> list[ValidationIssue]:
    text = read_file(path)
    if not text:
        return [ValidationIssue(path, "file is missing or empty")]

    issues = _validate_required_headings(path, text, REQUIRED_GRAPH_HEADINGS)

    snapshot = extract_section(text, "## Iteration Snapshot")
    for label in ("- Iteration:", "- Graph delta summary:", "- New nodes:", "- New edges:"):
        if label not in snapshot:
            issues.append(ValidationIssue(path, f"Iteration Snapshot missing line `{label}`"))
    for label in ("Iteration", "New nodes", "New edges"):
        issues.extend(_validate_range(path, label, _extract_number(label, snapshot), minimum=0.0))

    goals = bullet_lines(extract_section(text, "## Goals"))
    if not goals or any(is_none_marker(line) for line in goals):
        issues.append(ValidationIssue(path, "Goals must contain at least one goal node"))
    for heading in ("## Goals", "## Constraints", "## Observations"):
        body = extract_section(text, heading)
        lines = bullet_lines(body)
        if not lines:
            issues.append(ValidationIssue(path, f"{heading} must contain bullets or `- (none)`"))
            continue
        for line in lines:
            if is_none_marker(line):
                continue
            match = re.search(r"`([^`]+)`", line)
            if match and is_placeholder_identifier(match.group(1)):
                issues.append(ValidationIssue(path, f"{heading} contains placeholder identifier `{match.group(1)}`"))

    active_lines = bullet_lines(extract_section(text, "## Active Opportunities"))
    if not active_lines:
        issues.append(ValidationIssue(path, "Active Opportunities must contain bullets or `- (none)`"))
    elif not any(is_none_marker(line) for line in active_lines):
        for line in active_lines:
            match = re.search(r"`([^`]+)`", line)
            if not match:
                issues.append(ValidationIssue(path, "Active Opportunities contains malformed opportunity line"))
                continue
            opportunity_id = match.group(1).strip()
            if is_placeholder_identifier(opportunity_id):
                issues.append(ValidationIssue(path, f"Active Opportunities contains placeholder opportunity `{opportunity_id}`"))
            _confidence_levels = {"low": 0.3, "medium": 0.6, "high": 0.9}
            for field in GRAPH_NUMERIC_FIELDS:
                value_match = re.search(rf"{field}=(-?\d+(?:\.\d+)?)", line)
                if not value_match:
                    # Accept confidence level names (low/medium/high)
                    if field == "confidence":
                        level_match = re.search(r"confidence=(low|medium|high)\b", line)
                        if level_match:
                            continue  # valid level name, skip numeric check
                    issues.append(ValidationIssue(path, f"Active Opportunities missing field `{field}=`"))
                    continue
                value = float(value_match.group(1))
                if field in {"relevance", "impact", "confidence", "expected_value"}:
                    issues.extend(_validate_range(path, field, value, minimum=0.0, maximum=1.0))
                else:
                    issues.extend(_validate_range(path, field, value, minimum=0.0))
            if "status=" not in line:
                issues.append(ValidationIssue(path, "Active Opportunities entries must include `status=`"))

    promoted_lines = bullet_lines(extract_section(text, "## Promoted Opportunities"))
    if not promoted_lines:
        issues.append(ValidationIssue(path, "Promoted Opportunities must contain bullets or `- (none)`"))
    elif not any(is_none_marker(line) for line in promoted_lines):
        for line in promoted_lines:
            match = re.search(r"`([^`]+)`", line)
            if not match:
                issues.append(ValidationIssue(path, "Promoted Opportunities contains malformed entry"))
                continue
            opp_id = match.group(1).strip()
            if is_placeholder_identifier(opp_id):
                issues.append(ValidationIssue(path, f"Promoted Opportunities contains placeholder opportunity `{opp_id}`"))
            if "promoted_to=" not in line or "reason=" not in line:
                issues.append(ValidationIssue(path, "Promoted Opportunities entries must include `promoted_to=` and `reason=`"))

    dormant_lines = bullet_lines(extract_section(text, "## Dormant Opportunities"))
    if not dormant_lines:
        issues.append(ValidationIssue(path, "Dormant Opportunities must contain bullets or `- (none)`"))
    elif not any(is_none_marker(line) for line in dormant_lines):
        for line in dormant_lines:
            match = re.search(r"`([^`]+)`", line)
            if not match:
                issues.append(ValidationIssue(path, "Dormant Opportunities contains malformed entry"))
                continue
            if is_placeholder_identifier(match.group(1).strip()):
                issues.append(ValidationIssue(path, f"Dormant Opportunities contains placeholder `{match.group(1)}`"))
            if "dormant_since=" not in line:
                issues.append(ValidationIssue(path, "Dormant Opportunities entries must include `dormant_since=`"))
            if "cooldown_until=" not in line:
                issues.append(ValidationIssue(path, "Dormant Opportunities entries must include `cooldown_until=`"))

    lesson_lines = bullet_lines(extract_section(text, "## Lessons"))
    if not lesson_lines:
        issues.append(ValidationIssue(path, "Lessons must contain bullets or `- (none)`"))
    elif not any(is_none_marker(line) for line in lesson_lines):
        for line in lesson_lines:
            match = re.search(r"`([^`]+)`", line)
            if not match:
                issues.append(ValidationIssue(path, "Lessons contains malformed entry"))
                continue
            if "ttl=" not in line:
                issues.append(ValidationIssue(path, "Lessons entries must include `ttl=`"))
            if "severity=" not in line:
                issues.append(ValidationIssue(path, "Lessons entries must include `severity=`"))

    edge_lines = bullet_lines(extract_section(text, "## Edges"))
    if not edge_lines:
        issues.append(ValidationIssue(path, "Edges must contain bullets or `- (none)`"))
    elif not any(is_none_marker(line) for line in edge_lines):
        for line in edge_lines:
            if not re.match(r"- `[^`]+` -> `[^`]+` \| relation=[^\n]+", line):
                issues.append(ValidationIssue(path, "Edges contains malformed edge line"))
    return issues


def _validate_run_state(path: Path) -> list[ValidationIssue]:
    text = read_file(path)
    if not text:
        return [ValidationIssue(path, "file is missing or empty")]

    issues = _validate_required_headings(path, text, REQUIRED_RUN_STATE_HEADINGS)
    for field in RUN_STATE_NUMERIC_FIELDS:
        if _extract_number(field, text) is None:
            issues.append(ValidationIssue(path, f"missing numeric field `{field}`"))
    for field in ("Contract utility",):
        issues.extend(_validate_range(path, field, _extract_number(field, text), minimum=0.0, maximum=1.0))
    for field in ("Opportunity pressure", "Remaining graph value", "Divergence threshold", "Stable loops", "New graph nodes", "New graph edges", "Graph delta"):
        issues.extend(_validate_range(path, field, _extract_number(field, text), minimum=0.0))
    for label in ("- Top opportunity:", "- Next task:", "- Next task track:"):
        if label not in text:
            issues.append(ValidationIssue(path, f"missing field `{label}`"))
    for label in ("Baseline floor satisfied", "Original spec complete", "Done"):
        match = re.search(rf"- {re.escape(label)}:\s*(true|false)", text)
        if not match:
            issues.append(ValidationIssue(path, f"`{label}` must be `true` or `false`"))
    for label in (
        "- Unit tests:",
        "- Integration tests:",
        "- End-to-end/browser:",
        "- Build:",
        "- Lint/typecheck:",
        "- Manual/browser review:",
        "- Story test updates:",
        "- Verification commands:",
    ):
        if label not in text:
            issues.append(ValidationIssue(path, f"Verification missing line `{label}`"))

    current = extract_section(text, "## Current")
    verification = extract_section(text, "## Verification")
    selected_story = text_after("Selected story", current).strip().strip("`")
    if selected_story and selected_story.lower() not in {"none", "(none)"}:
        for label in (
            "Unit tests",
            "Integration tests",
            "End-to-end/browser",
            "Build",
            "Lint/typecheck",
            "Manual/browser review",
            "Story test updates",
            "Verification commands",
        ):
            if not text_after(label, verification).strip():
                issues.append(ValidationIssue(path, f"`{label}` must be recorded when a story is selected"))
    return issues


def _cross_validate(project_dir: Path) -> list[ValidationIssue]:
    ralph_dir = project_dir / ".ralph"
    intent_text = read_file(ralph_dir / "intent.md")
    plan_text = read_file(ralph_dir / "plan.md")
    requirements_text = read_file(ralph_dir / "requirements.md")
    graph_text = read_file(ralph_dir / "graph.md")
    run_state_text = read_file(ralph_dir / "run-state.md")

    issues: list[ValidationIssue] = []

    story_ids = _extract_task_ids(plan_text, "## Commitment Task Pool") | _extract_task_ids(plan_text, "## Exploration Task Pool")
    exploration_story_ids = _extract_task_ids(plan_text, "## Exploration Task Pool")
    commitment_lines = _extract_task_lines(extract_section(plan_text, "## Commitment Task Pool"))
    active_opportunity_ids = _extract_graph_ids(graph_text, "## Active Opportunities")
    promoted_pairs = re.findall(r"- `([^`]+)` \| promoted_to=`([^`]+)` \| reason=", extract_section(graph_text, "## Promoted Opportunities"))
    graph_node_ids = (
        _extract_graph_ids(graph_text, "## Goals")
        | _extract_graph_ids(graph_text, "## Constraints")
        | _extract_graph_ids(graph_text, "## Observations")
        | active_opportunity_ids
    )
    edge_lines = bullet_lines(extract_section(graph_text, "## Edges"))

    top_opportunity = _normalize_reference_value(text_after("Top opportunity", run_state_text), ("opp", "graph"))
    next_task = _normalize_reference_value(text_after("Next task", run_state_text), ("story", "explore"))
    next_task_track = text_after("Next task track", run_state_text).strip().lower()
    if top_opportunity.lower() in {"none", "(none)"}:
        top_opportunity = ""
    if next_task.lower() in {"none", "(none)"}:
        next_task = ""

    contract_threshold = _extract_number("Contract threshold", intent_text) or 0.0
    graph_threshold = _extract_number("Remaining graph value threshold", intent_text) or 0.0
    stable_required = int(_extract_number("Stable iterations required", intent_text) or 0.0)
    graph_max_nodes = int(_extract_number("Graph max nodes", intent_text) or 0.0)
    graph_max_edges = int(_extract_number("Graph max edges", intent_text) or 0.0)
    opportunity_cap = int(_extract_number("Active opportunity cap", intent_text) or 0.0)
    story_max_size = _extract_number("Story max size", intent_text) or 0.0

    contract_utility = _extract_number("Contract utility", run_state_text) or 0.0
    opportunity_pressure = _extract_number("Opportunity pressure", run_state_text) or 0.0
    remaining_graph_value = _extract_number("Remaining graph value", run_state_text) or 0.0
    divergence_threshold = _extract_number("Divergence threshold", run_state_text) or 0.0
    stable_loops = int(_extract_number("Stable loops", run_state_text) or 0.0)
    baseline_floor = text_after("Baseline floor satisfied", run_state_text).lower() == "true"
    original_spec_complete = text_after("Original spec complete", run_state_text).lower() == "true"
    done = text_after("Done", run_state_text).lower() == "true"

    extracted_fr_ids: set[str] = set()
    for line in bullet_lines(extract_section(requirements_text, "## Functional Requirements")):
        if is_none_marker(line):
            continue
        match = re.search(r"`(FR-[^`]+)`", line)
        if match:
            extracted_fr_ids.add(match.group(1).strip())

    intent_criteria: list[tuple[str, float]] = []
    for line in _extract_task_lines(extract_section(intent_text, "## Required Criteria")):
        weight_match = re.search(r"weight=(-?\d+(?:\.\d+)?)", line)
        if weight_match:
            label_parts: list[str] = []
            payload = re.sub(r"^- \[[ x]\]\s*", "", line).strip()
            for part in (segment.strip() for segment in payload.split("|")):
                lowered = part.lower()
                if lowered.startswith(("weight=", "current_score=", "notes=")):
                    continue
                cleaned = part.strip().strip("`")
                if cleaned:
                    label_parts.append(cleaned)
            if label_parts:
                intent_criteria.append((" ".join(label_parts), float(weight_match.group(1))))

    commitment_coverage: set[str] = set()
    for line in commitment_lines:
        source_match = re.search(r"source=([^|]+)", line)
        if not source_match:
            continue
        source_text = source_match.group(1)
        commitment_coverage.update(re.findall(r"FR-[A-Za-z0-9_-]+", source_text))

    for story_id, line in [
        (match.group(1).strip(), line)
        for line in _extract_task_lines(extract_section(plan_text, "## Commitment Task Pool")) + _extract_task_lines(extract_section(plan_text, "## Exploration Task Pool"))
        for match in [re.search(r"`([^`]+)`", line)]
        if match
    ]:
        size_match = re.search(r"size=(-?\d+(?:\.\d+)?)", line)
        if size_match and float(size_match.group(1)) > story_max_size:
            issues.append(ValidationIssue(ralph_dir / "plan.md", f"story `{story_id}` exceeds Story max size"))

    if len(graph_node_ids) > graph_max_nodes:
        issues.append(ValidationIssue(ralph_dir / "graph.md", f"graph has {len(graph_node_ids)} nodes but max is {graph_max_nodes}"))
    real_edges = [] if any(is_none_marker(line) for line in edge_lines) else edge_lines
    if len(real_edges) > graph_max_edges:
        issues.append(ValidationIssue(ralph_dir / "graph.md", f"graph has {len(real_edges)} edges but max is {graph_max_edges}"))
    if len(active_opportunity_ids) > opportunity_cap:
        issues.append(ValidationIssue(ralph_dir / "graph.md", f"graph has {len(active_opportunity_ids)} active opportunities but cap is {opportunity_cap}"))
    incomplete_exploration_ids = _extract_incomplete_task_ids(plan_text, "## Exploration Task Pool")
    if incomplete_exploration_ids and not active_opportunity_ids and not promoted_pairs:
        issues.append(ValidationIssue(ralph_dir / "graph.md", "exploration task pool exists but the graph has no active opportunities to justify it"))
    for fr_id in sorted(extracted_fr_ids - commitment_coverage):
        issues.append(ValidationIssue(ralph_dir / "plan.md", f"commitment task pool is missing coverage for `{fr_id}` from requirements.md"))
    if extracted_fr_ids and intent_criteria:
        highest_weight = max(weight for _, weight in intent_criteria)
        fr_criteria = [
            (name, weight)
            for name, weight in intent_criteria
            if any(token in name.lower() for token in ("functional requirement", "fr completion", "requirements coverage", "fr coverage"))
        ]
        if not fr_criteria:
            issues.append(ValidationIssue(ralph_dir / "intent.md", "Required Criteria must include a functional-requirements completion criterion when requirements.md contains FR entries"))
        else:
            fr_highest = max(weight for _, weight in fr_criteria)
            non_fr_highest = max(
                (weight for name, weight in intent_criteria if (name, weight) not in fr_criteria),
                default=float("-inf"),
            )
            if fr_highest <= non_fr_highest:
                issues.append(ValidationIssue(ralph_dir / "intent.md", "Functional-requirements completion must have the highest criterion weight"))

    non_goal_lines = [line for line in bullet_lines(extract_section(requirements_text, "## Non-Goals")) if not is_none_marker(line)]
    anti_goal_lines = [line for line in bullet_lines(extract_section(intent_text, "## Anti-Goals")) if not is_none_marker(line)]
    if non_goal_lines and not anti_goal_lines:
        issues.append(ValidationIssue(ralph_dir / "intent.md", "Anti-Goals must reflect the PRD non-goals summarized in requirements.md"))

    ux_lines = [line for line in bullet_lines(extract_section(requirements_text, "## UX and Interface Notes")) if not is_none_marker(line)]
    if ux_lines and not any(any(token in name.lower() for token in ("ux", "interface", "usability", "accessibility")) for name, _ in intent_criteria):
        issues.append(ValidationIssue(ralph_dir / "intent.md", "Required Criteria must reflect the PRD UX and interface notes summarized in requirements.md"))

    nfr_lines = [line for line in bullet_lines(extract_section(requirements_text, "## Non-Functional Requirements")) if not is_none_marker(line)]
    if nfr_lines and not any(any(token in name.lower() for token in ("non-functional", "reliability", "performance", "security", "state handling")) for name, _ in intent_criteria):
        issues.append(ValidationIssue(ralph_dir / "intent.md", "Required Criteria must reflect the PRD non-functional requirements summarized in requirements.md"))

    for opp_id, story_id in promoted_pairs:
        if story_id not in story_ids:
            issues.append(ValidationIssue(ralph_dir / "graph.md", f"promoted opportunity `{opp_id}` points to missing story `{story_id}`"))
        elif story_id not in exploration_story_ids:
            issues.append(ValidationIssue(ralph_dir / "graph.md", f"promoted opportunity `{opp_id}` must point to an exploration story"))

    for line in real_edges:
        match = re.match(r"- `([^`]+)` -> `([^`]+)` \| relation=([^\n]+)", line)
        if not match:
            continue
        if match.group(1).strip() not in graph_node_ids or match.group(2).strip() not in graph_node_ids:
            issues.append(ValidationIssue(ralph_dir / "graph.md", "edge points to a missing graph node"))

    if top_opportunity == "graph:discovery-debt":
        pass
    elif top_opportunity and top_opportunity not in active_opportunity_ids:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", f"top opportunity `{top_opportunity}` is not present in graph opportunities"))
    if next_task and next_task not in story_ids:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", f"next task `{next_task}` is not present in the plan"))
    if next_task and next_task_track:
        if next_task in exploration_story_ids and next_task_track != "exploration":
            issues.append(ValidationIssue(ralph_dir / "run-state.md", f"next task track for `{next_task}` should be `exploration`"))
        if next_task in story_ids - exploration_story_ids and next_task_track != "commitment":
            issues.append(ValidationIssue(ralph_dir / "run-state.md", f"next task track for `{next_task}` should be `commitment`"))

    if baseline_floor and contract_utility < contract_threshold:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", "Baseline floor satisfied cannot be true when Contract utility is below threshold"))
    if done and not baseline_floor:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", "Done cannot be true when Baseline floor satisfied is false"))
    if done and not original_spec_complete:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", "Done cannot be true when Original spec complete is false"))
    if done and remaining_graph_value > graph_threshold:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", "Done cannot be true when Remaining graph value exceeds threshold"))
    if done and opportunity_pressure > divergence_threshold:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", "Done cannot be true when Opportunity pressure exceeds divergence threshold"))
    if done and stable_loops < stable_required:
        issues.append(ValidationIssue(ralph_dir / "run-state.md", "Done cannot be true when Stable loops is below the configured requirement"))

    return issues


def validate_project(project_dir: Path, *, include_cross_validation: bool = True) -> list[ValidationIssue]:
    ralph_dir = project_dir / ".ralph"
    issues: list[ValidationIssue] = []
    issues.extend(_validate_intent(ralph_dir / "intent.md"))
    issues.extend(_validate_plan(ralph_dir / "plan.md"))
    issues.extend(_validate_environment(ralph_dir / "environment.md"))
    issues.extend(_validate_requirements(ralph_dir / "requirements.md"))
    issues.extend(_validate_graph(ralph_dir / "graph.md"))
    issues.extend(_validate_run_state(ralph_dir / "run-state.md"))
    if include_cross_validation:
        issues.extend(_cross_validate(project_dir))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Ralph state files")
    parser.add_argument("--mode", choices=("full", "bootstrap"), default="full")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    issues = validate_project(project_dir, include_cross_validation=args.mode == "full")
    if issues:
        for issue in issues:
            print(f"{issue.path}: {issue.message}")
        return 1
    print(f"Ralph state valid in {project_dir / '.ralph'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
