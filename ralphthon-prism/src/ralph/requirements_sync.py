from __future__ import annotations

import argparse
import re
from pathlib import Path

from .markdown_utils import bullet_lines, extract_section, read_file


FR_CRITERION_LINE = "- [ ] Functional requirements coverage and completion | weight=0.4 | current_score=0.0 | notes=Seeded from requirements inventory"
UX_CRITERION_LINE = "- [ ] Interface quality and usability meet the floor | weight=0.15 | current_score=0.0 | notes=Seeded from requirements inventory"
NFR_CRITERION_LINE = "- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.0 | notes=Seeded from requirements inventory"
FR_CRITERION_TOKENS = (
    "functional requirement",
    "fr completion",
    "requirements coverage",
    "fr coverage",
)
LANDING_TASK_LINE = (
    "- [ ] `story:landing-page` | priority=2 | size=1 | title=Landing page communicates the 10-minute profile promise and starts the flow "
    "| outcome=Marketing landing page explains value, product flow, and immediate next action so a user can start without signing in "
    "| acceptance=Landing page renders product promise, core loop, and start CTA; mobile and desktop remain readable; CTA leads into anonymous interview start "
    "| source=PRD.md V1 Scope, PRD.md Core User Flow, PRD.md Information Architecture "
    "| kind=design | skill=taste-skill | test_plan=Browser: landing renders and CTA starts flow; Browser: responsive layout review"
)
SCAFFOLD_TASK_LINE = (
    "- [ ] `story:project-scaffold` | priority=1 | size=1 | title=Scaffold Next.js app with Neon Postgres and anonymous visitor plumbing "
    "| outcome=Next.js app boots with Drizzle ORM, Neon Postgres connection, signed cookie/session middleware, and no authentication UI or account system "
    "| acceptance=`npm run dev` starts the app; database migrations run successfully against Neon Postgres; health check endpoint responds; no auth screens/routes are introduced "
    "| source=FR-1, PRD.md resolved launch decisions, PRD.md architecture choices "
    "| test_plan=Unit: config/env loading; Integration: Neon connection and migration path work; Browser: app loads at localhost without auth gate"
)
UX_CRITERION_TOKENS = (
    "ux",
    "interface",
    "usability",
    "accessibility",
)
NFR_CRITERION_TOKENS = (
    "non-functional",
    "reliability",
    "performance",
    "security",
    "state handling",
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n")


def _replaceextract_section(text: str, heading: str, body: str) -> str:
    replacement = f"{heading}\n{body.strip()}\n"
    pattern = rf"{re.escape(heading)}\n.*?(?=\n## |\Z)"
    if re.search(pattern, text, re.DOTALL):
        return re.sub(pattern, replacement.rstrip(), text, count=1, flags=re.DOTALL)
    suffix = "" if text.endswith("\n") else "\n"
    return f"{text}{suffix}\n{replacement}"


def _clean_summary_text(line: str) -> str:
    return re.sub(r"\s*\|\s*source=[^\n]+$", "", line[2:].strip()).strip()


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "requirement"


def _is_fr_criterion(line: str) -> bool:
    lowered = line.lower()
    return any(token in lowered for token in FR_CRITERION_TOKENS)


def _has_ux_content(requirements_text: str) -> bool:
    return any(line.lower() not in {"- (none)", "- none"} for line in bullet_lines(extract_section(requirements_text, "## UX and Interface Notes")))


def _has_nfr_content(requirements_text: str) -> bool:
    return any(
        line.lower() not in {"- (none)", "- none"}
        for line in bullet_lines(extract_section(requirements_text, "## Non-Functional Requirements"))
    )


def _criterion_matches_tokens(line: str, tokens: tuple[str, ...]) -> bool:
    lowered = line.lower()
    return any(token in lowered for token in tokens)


def _is_structured_criterion_line(line: str) -> bool:
    return line.startswith("- [") and all(token in line for token in ("weight=", "current_score=", "notes="))


def _ensure_structured_criterion(criteria_lines: list[str], tokens: tuple[str, ...], default_line: str) -> list[int]:
    matching_indices = [index for index, line in enumerate(criteria_lines) if _criterion_matches_tokens(line, tokens)]
    if not matching_indices:
        criteria_lines.append(default_line)
        return [len(criteria_lines) - 1]
    primary_index = matching_indices[0]
    if not _is_structured_criterion_line(criteria_lines[primary_index]):
        criteria_lines[primary_index] = default_line
    return matching_indices


def _extract_weight(line: str) -> float:
    match = re.search(r"weight=(-?\d+(?:\.\d+)?)", line)
    return float(match.group(1)) if match else 0.0


def _set_weight(line: str, weight: float) -> str:
    rendered_weight = f"{weight:.1f}"
    if "weight=" in line:
        return re.sub(r"weight=(-?\d+(?:\.\d+)?)", f"weight={rendered_weight}", line, count=1)
    return f"{line} | weight={rendered_weight}"


def _sanitize_task_field(value: str) -> str:
    return re.sub(r"\s+", " ", value.replace("|", "/").replace("\n", " ")).strip()


def _extract_source_value(line: str) -> str:
    match = re.search(r"source=([^|]+)", line)
    return match.group(1).strip() if match else ""


def _set_source_value(line: str, source_value: str) -> str:
    sanitized = _sanitize_task_field(source_value)
    if "source=" in line:
        return re.sub(r"source=([^|]+)", f"source={sanitized}", line, count=1)
    if "| test_plan=" in line:
        return line.replace("| test_plan=", f"| source={sanitized} | test_plan=", 1)
    return f"{line} | source={sanitized}"


def _set_priority_value(line: str, priority: int) -> str:
    if "priority=" in line:
        return re.sub(r"priority=(-?\d+(?:\.\d+)?)", f"priority={priority}", line, count=1)
    return f"{line} | priority={priority}"


def _extract_task_id(line: str) -> str:
    match = re.search(r"`([^`]+)`", line)
    return match.group(1).strip() if match else ""


def _extract_inline_float(line: str, key: str) -> float:
    match = re.search(rf"{re.escape(key)}=(-?\d+(?:\.\d+)?)", line)
    return float(match.group(1)) if match else 0.0


def _set_inline_float(line: str, key: str, value: float) -> str:
    rendered = f"{value:.2f}"
    if f"{key}=" in line:
        return re.sub(rf"{re.escape(key)}=(-?\d+(?:\.\d+)?)", f"{key}={rendered}", line, count=1)
    return f"{line} | {key}={rendered}"


def _replace_or_append_line(body: str, prefix: str, new_line: str) -> str:
    lines = [line.rstrip() for line in body.splitlines() if line.strip()]
    normalized_prefix = prefix.strip()
    for index, line in enumerate(lines):
        if line.strip().startswith(normalized_prefix):
            lines[index] = new_line
            break
    else:
        lines.append(new_line)
    return "\n".join(lines)


def _has_text_inextract_section(requirements_text: str, heading: str, needle: str) -> bool:
    return needle.lower() in extract_section(requirements_text, heading).lower()


def _has_landing_context(requirements_text: str) -> bool:
    lowered = requirements_text.lower()
    return any(
        token in lowered
        for token in (
            "marketing landing page",
            "**landing:**",
            "user lands on site",
            "landing page",
        )
    )


def _has_neon_launch_decision(requirements_text: str) -> bool:
    lowered = requirements_text.lower()
    return "neon postgres" in lowered


def _has_no_auth_launch_decision(requirements_text: str) -> bool:
    lowered = requirements_text.lower()
    return "no auth in v1" in lowered or "anonymous browser-scoped persistence" in lowered


def _fr_entries(requirements_text: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for line in bullet_lines(extract_section(requirements_text, "## Functional Requirements")):
        if line.lower() in {"- (none)", "- none"}:
            continue
        fr_id_match = re.search(r"`(FR-[^`]+)`", line)
        title_match = re.search(r"title=([^|]+)", line)
        summary_match = re.search(r"summary=([^|]+)", line)
        source_match = re.search(r"source=([^\n]+)$", line)
        if not fr_id_match:
            continue
        entries.append(
            {
                "id": fr_id_match.group(1).strip(),
                "title": title_match.group(1).strip() if title_match else fr_id_match.group(1).strip(),
                "summary": summary_match.group(1).strip() if summary_match else "",
                "source": source_match.group(1).strip() if source_match else "requirements.md",
            }
        )
    return entries


def _non_goal_entries(requirements_text: str) -> list[str]:
    entries: list[str] = []
    for line in bullet_lines(extract_section(requirements_text, "## Non-Goals")):
        if line.lower() in {"- (none)", "- none"}:
            continue
        entries.append(_clean_summary_text(line))
    return entries


def _sync_intent(intent_path: Path, requirements_text: str) -> None:
    text = read_file(intent_path)
    criteria_body = extract_section(text, "## Required Criteria")
    criteria_lines = bullet_lines(criteria_body)

    fr_indices = _ensure_structured_criterion(criteria_lines, FR_CRITERION_TOKENS, FR_CRITERION_LINE)

    non_fr_indices = [index for index, line in enumerate(criteria_lines) if not _is_fr_criterion(line)]
    highest_non_fr_weight = max((_extract_weight(criteria_lines[index]) for index in non_fr_indices), default=0.0)
    if highest_non_fr_weight >= 1.0:
        for index in non_fr_indices:
            if _extract_weight(criteria_lines[index]) >= 1.0:
                criteria_lines[index] = _set_weight(criteria_lines[index], 0.9)
        highest_non_fr_weight = max((_extract_weight(criteria_lines[index]) for index in non_fr_indices), default=0.0)

    fr_target_weight = min(1.0, max(0.4, highest_non_fr_weight + 0.1))
    if fr_target_weight <= highest_non_fr_weight:
        lowered_non_fr_weight = max(0.0, round(fr_target_weight - 0.1, 1))
        for index in non_fr_indices:
            if _extract_weight(criteria_lines[index]) >= fr_target_weight:
                criteria_lines[index] = _set_weight(criteria_lines[index], lowered_non_fr_weight)
        highest_non_fr_weight = max((_extract_weight(criteria_lines[index]) for index in non_fr_indices), default=0.0)
        fr_target_weight = min(1.0, max(0.4, highest_non_fr_weight + 0.1))

    criteria_lines[fr_indices[0]] = _set_weight(criteria_lines[fr_indices[0]], fr_target_weight)

    if _has_ux_content(requirements_text):
        _ensure_structured_criterion(criteria_lines, UX_CRITERION_TOKENS, UX_CRITERION_LINE)

    if _has_nfr_content(requirements_text):
        _ensure_structured_criterion(criteria_lines, NFR_CRITERION_TOKENS, NFR_CRITERION_LINE)

    text = _replaceextract_section(text, "## Required Criteria", "\n".join(criteria_lines))

    anti_goals_body = extract_section(text, "## Anti-Goals")
    anti_goal_lines = bullet_lines(anti_goals_body)
    anti_goal_texts = {_clean_summary_text(line).lower() for line in anti_goal_lines if line.lower() not in {"- (none)", "- none"}}
    for entry in _non_goal_entries(requirements_text):
        if entry.lower() not in anti_goal_texts:
            anti_goal_lines.append(f"- {entry}")
    if not anti_goal_lines:
        anti_goal_lines = ["- "]
    text = _replaceextract_section(text, "## Anti-Goals", "\n".join(anti_goal_lines))
    _write(intent_path, text)


def _sync_budget_with_plan(intent_path: Path, commitment_count: int) -> None:
    text = read_file(intent_path)
    budget_body = extract_section(text, "## Budget")
    budget_line = f"- Commitment budget: {max(commitment_count, 1)} (covers current commitment pool)"
    if budget_body:
        budget_body = _replace_or_append_line(budget_body, "- Commitment budget:", budget_line)
        text = _replaceextract_section(text, "## Budget", budget_body)
        _write(intent_path, text)


def _sync_plan(plan_path: Path, requirements_text: str) -> None:
    text = read_file(plan_path)
    commitment_body = extract_section(text, "## Commitment Task Pool")
    commitment_lines = [line.strip() for line in commitment_body.splitlines() if line.strip() and line.strip().lower() not in {"- (none)", "- none"}]
    original_commitment_lines = list(commitment_lines)
    deduped_commitment_lines: list[str] = []
    seen_task_ids: set[str] = set()
    for line in commitment_lines:
        match = re.search(r"`([^`]+)`", line)
        task_id = match.group(1).strip() if match else ""
        if task_id and task_id in seen_task_ids:
            continue
        if task_id:
            seen_task_ids.add(task_id)
        deduped_commitment_lines.append(line)
    commitment_lines = deduped_commitment_lines

    normalized_commitment_lines: list[str] = []
    for line in commitment_lines:
        source_text = _extract_source_value(line)
        source_frs = set(re.findall(r"FR-[A-Za-z0-9_-]+", source_text))
        line_frs = set(re.findall(r"FR-[A-Za-z0-9_-]+", line))
        missing_source_frs = sorted(line_frs - source_frs)
        if missing_source_frs:
            source_parts = [part.strip() for part in source_text.split(",") if part.strip()]
            source_parts = missing_source_frs + [part for part in source_parts if part not in missing_source_frs]
            line = _set_source_value(line, ", ".join(source_parts))
        normalized_commitment_lines.append(line)
    commitment_lines = normalized_commitment_lines

    if _has_no_auth_launch_decision(requirements_text):
        scaffold_index = next((index for index, line in enumerate(commitment_lines) if _extract_task_id(line) == "story:project-scaffold"), None)
        if scaffold_index is not None:
            commitment_lines[scaffold_index] = SCAFFOLD_TASK_LINE

    if _has_landing_context(requirements_text) and not any("landing" in line.lower() for line in commitment_lines):
        inserted = False
        updated_lines: list[str] = []
        for line in commitment_lines:
            if not inserted and _extract_task_id(line) == "story:project-scaffold":
                updated_lines.append(line)
                updated_lines.append(LANDING_TASK_LINE)
                inserted = True
                continue
            updated_lines.append(line)
        if not inserted:
            updated_lines.insert(0, LANDING_TASK_LINE)
        commitment_lines = updated_lines
        normalized_priorities: list[str] = []
        for index, line in enumerate(commitment_lines, start=1):
            normalized_priorities.append(_set_priority_value(line, index))
        commitment_lines = normalized_priorities

    covered_frs: set[str] = set()
    max_priority = 0
    for line in commitment_lines:
        covered_frs.update(re.findall(r"FR-[A-Za-z0-9_-]+", _extract_source_value(line)))
        priority_match = re.search(r"priority=(-?\d+(?:\.\d+)?)", line)
        if priority_match:
            max_priority = max(max_priority, int(float(priority_match.group(1))))

    new_lines: list[str] = []
    for offset, entry in enumerate(_fr_entries(requirements_text), start=1):
        if entry["id"] in covered_frs:
            continue
        task_id = f"story:{_slugify(entry['id'])}-{_slugify(entry['title'])}"
        summary = entry["summary"] or f"Deliver the next smallest verifiable slice of {entry['id']}"
        outcome = _sanitize_task_field(f"Advance {entry['id']} by implementing a small vertical slice of {entry['title']}: {summary}")
        acceptance = _sanitize_task_field(f"A narrow, verifiable slice of {entry['id']} is implemented and traceable to the PRD requirement.")
        source = _sanitize_task_field(f"{entry['id']}, requirements.md, {entry['source']}")
        title = _sanitize_task_field(f"Cover {entry['id']}: {entry['title']}")
        test_plan = (
            f"Add or update targeted unit tests for {entry['id']}; add a flow-level integration check for the new slice; "
            "include browser/manual verification when the requirement changes user-facing behavior"
        )
        new_lines.append(
            f"- [ ] `{task_id}` | priority={max_priority + offset} | size=1 | "
            f"title={title} | outcome={outcome} | "
            f"acceptance={acceptance} | source={source} | test_plan={test_plan}"
        )

    if new_lines:
        if not commitment_lines or commitment_lines == ["- (none)"]:
            commitment_lines = []
        commitment_lines.extend(new_lines)

    if commitment_lines != original_commitment_lines or new_lines:
        text = _replaceextract_section(text, "## Commitment Task Pool", "\n".join(commitment_lines))
        reprioritization = extract_section(text, "## Reprioritization Notes")
        reprioritization = _replace_or_append_line(
            reprioritization,
            "  - Scaffold must come first",
            "  - Scaffold must come first because the repo is greenfield and the launch stack is fixed (Next.js, Neon Postgres, anonymous visitor flow, no auth)",
        )
        if _has_landing_context(requirements_text):
            reprioritization = _replace_or_append_line(
                reprioritization,
                "  - Landing is part of the explicit V1 scope",
                "  - Landing is part of the explicit V1 scope and the first user-visible step in the PRD flow",
            )
        text = _replaceextract_section(text, "## Reprioritization Notes", reprioritization)
        _write(plan_path, text)


def _sync_graph(graph_path: Path, requirements_text: str) -> None:
    text = read_file(graph_path)
    constraints_body = extract_section(text, "## Constraints")
    constraint_lines = bullet_lines(constraints_body)
    if _has_neon_launch_decision(requirements_text):
        neon_line = "- `constraint:neon-postgres` | notes=Neon Postgres is the primary system of record for application data in V1"
        if not any("constraint:neon-postgres" in line for line in constraint_lines):
            constraint_lines = [line for line in constraint_lines if line.lower() not in {"- (none)", "- none"}]
            constraint_lines.append(neon_line)
            text = _replaceextract_section(text, "## Constraints", "\n".join(constraint_lines))

    active_body = extract_section(text, "## Active Opportunities")
    active_lines = [line.strip() for line in active_body.splitlines() if line.strip()]
    updated_active_lines: list[str] = []
    changed = False
    for line in active_lines:
        if line.lower() in {"- (none)", "- none"}:
            updated_active_lines.append(line)
            continue
        relevance = _extract_inline_float(line, "relevance")
        impact = _extract_inline_float(line, "impact")
        expected_value = _extract_inline_float(line, "expected_value")
        confidence = _extract_inline_float(line, "confidence")
        if all(value == 0.0 for value in (relevance, impact, expected_value, confidence)):
            base_score = _extract_inline_float(line, "score")
            relevance = min(0.9, max(0.45, 0.45 + base_score * 0.60))
            impact = min(0.9, max(0.5, 0.50 + base_score * 0.55))
            expected_value = min(0.85, max(0.45, 0.40 + base_score * 0.60))
            confidence = min(0.8, max(0.45, 0.40 + base_score * 0.45))
            line = _set_inline_float(line, "relevance", relevance)
            line = _set_inline_float(line, "impact", impact)
            line = _set_inline_float(line, "expected_value", expected_value)
            line = _set_inline_float(line, "confidence", confidence)
            changed = True
        updated_active_lines.append(line)
    if changed:
        text = _replaceextract_section(text, "## Active Opportunities", "\n".join(updated_active_lines))

    snapshot_body = extract_section(text, "## Iteration Snapshot")
    edge_lines = [line for line in bullet_lines(extract_section(text, "## Edges")) if line.lower() not in {"- (none)", "- none"}]
    if snapshot_body:
        snapshot_body = _replace_or_append_line(snapshot_body, "- New edges:", f"- New edges: {len(edge_lines)}")
        text = _replaceextract_section(text, "## Iteration Snapshot", snapshot_body)

    _write(graph_path, text)


def sync_requirements(project_dir: Path) -> None:
    requirements_path = project_dir / ".ralph" / "requirements.md"
    requirements_text = read_file(requirements_path)
    if not requirements_text:
        return
    _sync_intent(project_dir / ".ralph" / "intent.md", requirements_text)
    _sync_plan(project_dir / ".ralph" / "plan.md", requirements_text)
    commitment_lines = [
        line
        for line in bullet_lines(extract_section(read_file(project_dir / ".ralph" / "plan.md"), "## Commitment Task Pool"))
        if line.lower() not in {"- (none)", "- none"}
    ]
    _sync_budget_with_plan(project_dir / ".ralph" / "intent.md", len(commitment_lines))
    _sync_graph(project_dir / ".ralph" / "graph.md", requirements_text)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync PRD requirements inventory into Ralph intent and plan state")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()
    project_dir = Path(args.project_dir).resolve()
    sync_requirements(project_dir)
    print(f"Synchronized requirements into Ralph state for {project_dir / '.ralph'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
