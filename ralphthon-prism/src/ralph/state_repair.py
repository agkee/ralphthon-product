from __future__ import annotations

import argparse
import re
from pathlib import Path

from .markdown_utils import PLACEHOLDER_IDENTIFIERS, is_placeholder_identifier


INTENT_SECTIONS = (
    ("## Summary", ("- Project:", "- User outcome:")),
    (
        "## Source Inputs",
        ("- PRD or spec files:", "- Repository signals:", "- Missing context:"),
    ),
    (
        "## Original Spec Floor",
        ("- Non-negotiable outcomes:", "- Explicit scope floor:"),
    ),
    (
        "## Required Criteria",
        (
            "- [ ] Functional requirements coverage and completion | weight=0.4 | current_score=0.0 | notes=",
            "- [ ] Core behavior is correct and tested | weight=0.2 | current_score=0.0 | notes=",
            "- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.0 | notes=",
            "- [ ] Interface quality and usability meet the floor | weight=0.15 | current_score=0.0 | notes=",
            "- [ ] Documentation and developer workflow stay current | weight=0.1 | current_score=0.0 | notes=",
        ),
    ),
    ("## Anti-Goals", ("- ",)),
    ("## Budget", ("- Commitment budget: 10", "- Exploration budget: 2")),
    (
        "## Thresholds",
        (
            "- Contract threshold: 0.9",
            "- Divergence base: 0.08",
            "- Divergence alignment factor: 0.25",
            "- Stable iterations required: 3",
            "- Remaining graph value threshold: 0.15",
            "- Graph max nodes: 20",
            "- Graph max edges: 30",
            "- Active opportunity cap: 5",
            "- Story max size: 2",
        ),
    ),
)

PLAN_SECTIONS = (
    (
        "## Commitment Task Pool",
        (
            "- [ ] `story:define-baseline` | priority=1 | size=1 | title=Define the first baseline slice | outcome=The repo has a concrete first implementation slice tied to the floor | acceptance=A single narrow baseline story is clear enough to implement next loop | source=PRD floor, README, repo entrypoints | test_plan=Add or update the smallest targeted test coverage that proves the baseline slice is ready to implement safely",
        ),
    ),
    ("## Exploration Task Pool", ("- (none)",)),
    (
        "## Reprioritization Notes",
        ("- Last reprioritized iteration: 0", "- Why the current top tasks are on top:"),
    ),
)

ENVIRONMENT_SECTIONS = (
    (
        "## Sources",
        (
            "- Loaded env files: (none)",
            "- Inventory generated from: repo scan found no explicit env references",
            "- Generated at:",
            "- Secret values stored in Ralph state: no",
        ),
    ),
    ("## Available Variables", ("- (none)",)),
    ("## Inferred Required Variables", ("- (none)",)),
    ("## Missing Variables", ("- (none)",)),
    (
        "## Notes",
        (
            "- Use `.env.ralph` for project secrets Ralph should load during init and execution.",
            "- Do not copy secret values into `.ralph/` files; record variable names and readiness only.",
            "- If a required variable is missing, Ralph should treat it as missing context and plan accordingly.",
        ),
    ),
)

GRAPH_SECTIONS = (
    (
        "## Iteration Snapshot",
        (
            "- Iteration: 0",
            "- Graph delta summary:",
            "- New nodes: 0",
            "- New edges: 0",
        ),
    ),
    ("## Goals", ("- `goal:baseline` | notes=Deliver the first working baseline slice",)),
    ("## Constraints", ("- (none)",)),
    ("## Observations", ("- (none)",)),
    ("## Active Opportunities", ("- (none)",)),
    ("## Promoted Opportunities", ("- (none)",)),
    ("## Dormant Opportunities", ("- (none)",)),
    ("## Lessons", ("- (none)",)),
    ("## Edges", ("- (none)",)),
)

RUN_STATE_SECTIONS = (
    (
        "## Current",
        (
            "- Iteration: 0",
            "- Selected story:",
            "- Track:",
            "- Reason:",
        ),
    ),
    (
        "## Metrics",
        (
            "- Contract utility: 0.0",
            "- Opportunity pressure: 0.0",
            "- Remaining graph value: 0.0",
            "- Divergence threshold: 0.0",
        ),
    ),
    (
        "## Decisions",
        (
            "- Top opportunity:",
            "- Next task:",
            "- Next task track:",
        ),
    ),
    (
        "## Verification",
        (
            "- Unit tests:",
            "- Integration tests:",
            "- End-to-end/browser:",
            "- Build:",
            "- Lint/typecheck:",
            "- Manual/browser review:",
            "- Story test updates:",
            "- Verification commands:",
        ),
    ),
    (
        "## Completion",
        (
            "- Stable loops: 0",
            "- Baseline floor satisfied: false",
            "- Original spec complete: false",
            "- Done: false",
        ),
    ),
    (
        "## Iteration Delta",
        (
            "- New graph nodes: 0",
            "- New graph edges: 0",
            "- Graph delta: 0.0",
        ),
    ),
)

NUMERIC_LINE_DEFAULTS = {
    "- Contract utility:": "0.0",
    "- Opportunity pressure:": "0.0",
    "- Remaining graph value:": "0.0",
    "- Divergence threshold:": "0.0",
    "- Stable loops:": "0",
    "- New graph nodes:": "0",
    "- New graph edges:": "0",
    "- Graph delta:": "0.0",
}

BOOLEAN_LINE_DEFAULTS = {
    "- Baseline floor satisfied:": "false",
    "- Original spec complete:": "false",
    "- Done:": "false",
}

DEFAULT_REQUIRED_CRITERIA = (
    "- [ ] Functional requirements coverage and completion | weight=0.4 | current_score=0.0 | notes=",
    "- [ ] Core behavior is correct and tested | weight=0.2 | current_score=0.0 | notes=",
    "- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.0 | notes=",
    "- [ ] Interface quality and usability meet the floor | weight=0.15 | current_score=0.0 | notes=",
    "- [ ] Documentation and developer workflow stay current | weight=0.1 | current_score=0.0 | notes=",
)



def _read_text(path: Path) -> str:
    try:
        return path.read_text()
    except FileNotFoundError:
        return ""


def _split_sections(text: str) -> tuple[str, dict[str, str], list[str]]:
    title = text.splitlines()[0].rstrip() if text.startswith("# ") else ""
    matches = list(re.finditer(r"^## [^\n]+$", text, re.MULTILINE))
    sections: dict[str, str] = {}
    order: list[str] = []
    for index, match in enumerate(matches):
        heading = match.group(0).rstrip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[heading] = text[start:end].strip("\n")
        order.append(heading)
    return title, sections, order


def _has_line(body: str, required_line: str) -> bool:
    if required_line.startswith("- ["):
        if "weight=" in required_line or "current_score=" in required_line:
            return "- [" in body and "weight=" in body and "current_score=" in body
        return "- [" in body
    prefix = required_line.split(":", 1)[0] + (":" if ":" in required_line else "")
    return any(line.strip().startswith(prefix) for line in body.splitlines())


def _normalize_section(body: str, required_lines: tuple[str, ...]) -> str:
    lines = [line.rstrip() for line in body.splitlines() if line.strip()]
    text = "\n".join(lines)
    for required_line in required_lines:
        if not _has_line(text, required_line):
            lines.append(required_line)
            text = "\n".join(lines)
    return "\n".join(lines).strip()


def _render_document(
    title: str,
    required_sections: tuple[tuple[str, tuple[str, ...]], ...],
    sections: dict[str, str],
    order: list[str],
) -> str:
    output = [title, ""]
    used: set[str] = set()
    for heading, required_lines in required_sections:
        output.extend((heading, _normalize_section(sections.get(heading, ""), required_lines), ""))
        used.add(heading)

    for heading in order:
        if heading in used:
            continue
        body = sections.get(heading, "").strip()
        if body:
            output.extend((heading, body, ""))
    return "\n".join(output).rstrip() + "\n"


def _canonicalize_numeric_and_boolean_lines(body: str) -> str:
    lines = [line.rstrip() for line in body.splitlines() if line.strip()]
    normalized: list[str] = []
    for line in lines:
        stripped = line.strip()
        replaced = False
        for prefix, fallback in NUMERIC_LINE_DEFAULTS.items():
            if stripped.startswith(prefix):
                match = re.search(r"- [^:]+:\s*([+-]?\d+(?:\.\d+)?)", stripped)
                normalized.append(f"{prefix} {match.group(1).lstrip('+') if match else fallback}")
                replaced = True
                break
        if replaced:
            continue
        for prefix, fallback in BOOLEAN_LINE_DEFAULTS.items():
            if stripped.startswith(prefix):
                match = re.search(rf"{re.escape(prefix)}\s*(true|false)", stripped, re.IGNORECASE)
                normalized.append(f"{prefix} {match.group(1).lower() if match else fallback}")
                replaced = True
                break
        if not replaced:
            normalized.append(stripped)
    return "\n".join(normalized)


def _extract_identifier(line: str) -> str:
    match = re.search(r"`([^`]+)`", line)
    return match.group(1).strip() if match else ""




def _canonicalize_task_section(body: str, *, default_none: bool) -> str:
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    normalized: list[str] = []
    seen_task_ids: set[str] = set()
    for line in lines:
        if line.lower() in {"- (none)", "- none"}:
            continue
        if line.startswith("- ["):
            task_id = _extract_identifier(line)
            if task_id and is_placeholder_identifier(task_id):
                continue
            if task_id and task_id in seen_task_ids:
                continue
            if "priority=" not in line:
                line = f"{line} | priority=1"
            if "size=" not in line:
                line = f"{line} | size=1"
            if "title=" not in line and "rationale=" not in line:
                line = f"{line} | title=Define the next small slice"
            if "outcome=" not in line and "rationale=" not in line:
                line = f"{line} | outcome=Deliver one concrete, loop-sized improvement"
            if "acceptance=" not in line:
                line = f"{line} | acceptance=One small implementation slice is complete and verifiable"
            if "source=" not in line:
                line = f"{line} | source=PRD floor or repository evidence"
            if "test_plan=" not in line:
                line = f"{line} | test_plan=Add or update targeted unit coverage plus the smallest necessary flow or browser checks for this slice"
            skill_match = re.search(r"skill=([^|]+)", line)
            kind_match = re.search(r"kind=([^|]+)", line)
            if skill_match and not kind_match:
                line = f"{line} | kind=design"
            if task_id:
                seen_task_ids.add(task_id)
        normalized.append(line)
    if not normalized and default_none:
        return "- (none)"
    return "\n".join(normalized)


def _canonicalize_required_criteria_section(body: str) -> str:
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    criteria_lines = [line for line in lines if line.startswith("- [")]
    other_lines = [line for line in lines if not line.startswith("- [")]
    while len(criteria_lines) < len(DEFAULT_REQUIRED_CRITERIA):
        criteria_lines.append(DEFAULT_REQUIRED_CRITERIA[len(criteria_lines)])
    return "\n".join(criteria_lines + other_lines)


def _canonicalize_graph_section(heading: str, body: str) -> str:
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if heading in {"## Constraints", "## Observations", "## Active Opportunities", "## Promoted Opportunities", "## Dormant Opportunities", "## Lessons", "## Edges"}:
        if not lines:
            return "- (none)"
    if heading == "## Active Opportunities":
        confidence_levels = {"low": "0.3", "medium": "0.6", "high": "0.9"}
        rendered: list[str] = []
        for line in lines:
            if line.lower() in {"- (none)", "- none"}:
                continue
            if not line.startswith("- `"):
                continue
            if is_placeholder_identifier(_extract_identifier(line)):
                continue
            for fragment in (
                "relevance=0.0",
                "impact=0.0",
                "expected_value=0.0",
                "confidence=0.0",
                "status=active",
            ):
                key = fragment.split("=", 1)[0]
                if f"{key}=" not in line:
                    line = f"{line} | {fragment}"
            # Normalize confidence level names (low/medium/high) to numeric values
            conf_match = re.search(r"confidence=(low|medium|high)\b", line)
            if conf_match:
                line = line.replace(f"confidence={conf_match.group(1)}", f"confidence={confidence_levels[conf_match.group(1)]}")
            rendered.append(line)
        return "\n".join(rendered) if rendered else "- (none)"
    if heading == "## Dormant Opportunities":
        rendered: list[str] = []
        for line in lines:
            if line.lower() in {"- (none)", "- none"}:
                continue
            if not line.startswith("- `"):
                continue
            if is_placeholder_identifier(_extract_identifier(line)):
                continue
            # Auto-repair missing dormant metadata
            if "dormant_since=" not in line:
                line = f"{line} | dormant_since=0"
            if "cooldown_until=" not in line:
                cooldown_match = re.search(r"dormant_since=(\d+)", line)
                dormant_since = int(cooldown_match.group(1)) if cooldown_match else 0
                line = f"{line} | cooldown_until={dormant_since + 3}"
            rendered.append(line)
        return "\n".join(rendered) if rendered else "- (none)"
    if heading == "## Promoted Opportunities":
        rendered = [
            line
            for line in lines
            if (
                line.startswith("- `")
                and not is_placeholder_identifier(_extract_identifier(line))
                and "promoted_to=" in line
                and "reason=" in line
                and not any(
                    is_placeholder_identifier(match.group(1))
                    for match in re.finditer(r"`([^`]+)`", line)
                )
            )
        ]
        return "\n".join(rendered) if rendered else "- (none)"
    if heading == "## Edges":
        rendered = []
        for line in lines:
            if not (line.startswith("- `") and "->" in line and "relation=" in line):
                continue
            identifiers = [match.group(1).strip() for match in re.finditer(r"`([^`]+)`", line)]
            if any(is_placeholder_identifier(identifier) for identifier in identifiers):
                continue
            rendered.append(line)
        return "\n".join(rendered) if rendered else "- (none)"
    cleaned_lines = []
    for line in lines:
        identifier = _extract_identifier(line)
        if identifier and is_placeholder_identifier(identifier):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines) if cleaned_lines else ("- (none)" if heading in {"## Constraints", "## Observations"} else "")


def _extract_iteration_from_run_state(text: str) -> int:
    match = re.search(r"## Current\n(?P<body>.*?)(?:\n## |\Z)", text, re.DOTALL)
    body = match.group("body") if match else text
    iteration = re.search(r"- Iteration:\s*(\d+)", body)
    return int(iteration.group(1)) if iteration else 0


def _replace_line_value(body: str, label: str, value: str) -> str:
    if re.search(rf"^- {re.escape(label)}:.*$", body, re.MULTILINE):
        return re.sub(rf"^- {re.escape(label)}:.*$", f"- {label}: {value}", body, count=1, flags=re.MULTILINE)
    return (body.rstrip() + f"\n- {label}: {value}").strip()


def _text_after(label: str, text: str) -> str:
    match = re.search(rf"- {re.escape(label)}:[ \t]*(.*)", text)
    return match.group(1).strip() if match else ""


def _numeric_after(label: str, text: str) -> float | None:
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
        cleaned = token_match.group(1).strip()
    else:
        cleaned = re.sub(r"\s*\(.*$", "", cleaned).strip("` ").strip()
    return cleaned


def repair_project_state(project_dir: Path) -> None:
    ralph_dir = project_dir / ".ralph"
    ralph_dir.mkdir(parents=True, exist_ok=True)

    intent_path = ralph_dir / "intent.md"
    title, sections, order = _split_sections(_read_text(intent_path))
    sections["## Required Criteria"] = _canonicalize_required_criteria_section(sections.get("## Required Criteria", ""))
    thresholds_body = sections.get("## Thresholds", "")
    stable_required = _numeric_after("Stable iterations required", thresholds_body)
    if stable_required is None or stable_required < 3.0:
        sections["## Thresholds"] = _replace_line_value(thresholds_body, "Stable iterations required", "3")
    intent_path.write_text(_render_document(title or "# Intent", INTENT_SECTIONS, sections, order))

    environment_path = ralph_dir / "environment.md"
    title, sections, order = _split_sections(_read_text(environment_path))
    environment_path.write_text(_render_document(title or "# Environment", ENVIRONMENT_SECTIONS, sections, order))

    graph_path = ralph_dir / "graph.md"
    run_state_path = ralph_dir / "run-state.md"
    title, sections, order = _split_sections(_read_text(run_state_path))
    sections = {
        heading: _canonicalize_numeric_and_boolean_lines(body)
        for heading, body in sections.items()
    }
    current_section = sections.get("## Current", "")
    decisions_section = sections.get("## Decisions", "")
    selected_story = _normalize_reference_value(_text_after("Selected story", current_section), ("story", "explore"))
    top_opportunity = _normalize_reference_value(_text_after("Top opportunity", decisions_section), ("opp", "graph"))
    next_task = _normalize_reference_value(_text_after("Next task", decisions_section), ("story", "explore"))
    sections["## Current"] = _replace_line_value(current_section, "Selected story", f"`{selected_story}`" if selected_story else "")
    sections["## Decisions"] = _replace_line_value(decisions_section, "Top opportunity", f"`{top_opportunity}`" if top_opportunity else "")
    sections["## Decisions"] = _replace_line_value(sections["## Decisions"], "Next task", f"`{next_task}`" if next_task else "")
    run_state_path.write_text(_render_document(title or "# Run State", RUN_STATE_SECTIONS, sections, order))
    run_state_iteration = _extract_iteration_from_run_state(run_state_path.read_text())

    plan_path = ralph_dir / "plan.md"
    title, sections, order = _split_sections(_read_text(plan_path))
    sections = {
        heading: (
            _canonicalize_task_section(body, default_none=(heading == "## Exploration Task Pool"))
            if heading in {"## Commitment Task Pool", "## Exploration Task Pool"}
            else body
        )
        for heading, body in sections.items()
    }
    if sections.get("## Commitment Task Pool", "").strip() in {"", "- (none)", "- none"}:
        sections["## Commitment Task Pool"] = (
            "- [ ] `story:define-baseline` | priority=1 | size=1 | title=Define the first baseline slice | "
            "outcome=The repo has a concrete first implementation slice tied to the floor | "
            "acceptance=A single narrow baseline story is clear enough to implement next loop | "
            "source=PRD floor, README, repo entrypoints | "
            "test_plan=Add or update the smallest targeted test coverage that proves the baseline slice is ready to implement safely"
        )
    sections["## Reprioritization Notes"] = _replace_line_value(
        sections.get("## Reprioritization Notes", ""),
        "Last reprioritized iteration",
        str(run_state_iteration),
    )
    plan_path.write_text(_render_document(title or "# Plan", PLAN_SECTIONS, sections, order))

    title, sections, order = _split_sections(_read_text(graph_path))
    sections = {heading: _canonicalize_graph_section(heading, body) for heading, body in sections.items()}
    sections["## Iteration Snapshot"] = _replace_line_value(
        sections.get("## Iteration Snapshot", ""),
        "Iteration",
        str(run_state_iteration),
    )
    graph_path.write_text(_render_document(title or "# Graph", GRAPH_SECTIONS, sections, order))


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair Ralph state into the default simplified schema")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()

    repair_project_state(Path(args.project_dir).resolve())
    print(f"Repaired Ralph state in {Path(args.project_dir).resolve() / '.ralph'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
