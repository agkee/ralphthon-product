"""Generate a completion report comparing initial requirements to delivered outcomes.

This module creates a comparison report when Ralph completes, showing:
- Initial requirements (from PRD/spec)
- Completed requirements (commitment tasks done)
- Divergence implementations (exploration tasks done)
- Any gaps or scope changes
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .evaluator import parse_plan, parse_intent, parse_run_state
from .markdown_utils import read_file, extract_section


@dataclass(frozen=True)
class InitialSnapshot:
    """Captures the initial state at init time for comparison."""
    functional_requirements: tuple[tuple[str, str, str], ...]  # (FR-id, title, source)
    commitment_story_ids: tuple[str, ...]
    intent_criteria: tuple[tuple[str, float], ...]  # (name, initial_weight)


@dataclass(frozen=True)
class CompletedTask:
    """Represents a completed task."""
    task_id: str
    title: str
    outcome: str
    acceptance: str
    source: str
    track: str  # 'commitment' or 'exploration'


@dataclass(frozen=True)
class CompletionReport:
    """The full completion comparison report."""
    final_iteration: int
    total_iterations: int
    contract_utility: float

    # Initial state
    initial_fr_count: int
    initial_commitment_count: int

    # Delivered
    completed_commitments: tuple[CompletedTask, ...]
    completed_explorations: tuple[CompletedTask, ...]

    # Coverage analysis
    frs_covered: tuple[str, ...]  # FR-ids that have at least one done commitment
    frs_uncovered: tuple[str, ...]  # FR-ids with no done commitment

    # Divergence analysis
    exploration_value_delivered: float  # Sum of linked opportunity values
    exploration_count: int

    # Scope changes
    scope_additions: tuple[str, ...]  # Tasks not in initial snapshot
    scope_removals: tuple[str, ...]  # Initial tasks that were dropped



def _parse_fr_entries(requirements_text: str) -> list[tuple[str, str, str]]:
    """Parse FR-* entries from requirements.md format."""
    fr_section = extract_section(requirements_text, "## Functional Requirements")
    entries: list[tuple[str, str, str]] = []
    for line in fr_section.splitlines():
        match = re.search(r"`(FR-[A-Za-z0-9_-]+)`\s*\|\s*title=([^|]+)\s*\|\s*[^|]*\s*\|\s*source=([^|]+)", line)
        if match:
            entries.append((match.group(1), match.group(2).strip(), match.group(3).strip()))
    return entries


def _parse_initial_commitment_ids(plan_text: str) -> list[str]:
    """Parse initial commitment task IDs from plan.md."""
    ids: list[str] = []
    section = extract_section(plan_text, "## Commitment Task Pool")
    for line in section.splitlines():
        match = re.search(r"`([^`]+)`", line)
        if match and not line.strip().startswith("- ("):
            ids.append(match.group(1))
    return ids


def _parse_initial_criteria(intent_text: str) -> list[tuple[str, float]]:
    """Parse initial criteria with weights from intent.md."""
    criteria: list[tuple[str, float]] = []
    section = extract_section(intent_text, "## Required Criteria")
    for line in section.splitlines():
        if not line.strip().startswith("- ["):
            continue
        name_match = re.match(r"- \[[ x]\] ([^|]+)\|", line)
        weight_match = re.search(r"weight=(-?\d+(?:\.\d+)?)", line)
        if name_match and weight_match:
            criteria.append((name_match.group(1).strip(), float(weight_match.group(1))))
    return criteria


def capture_initial_snapshot(project_dir: Path) -> InitialSnapshot:
    """Capture the initial state right after init for later comparison."""
    requirements_text = read_file(project_dir / ".ralph" / "requirements.md")
    plan_text = read_file(project_dir / ".ralph" / "plan.md")
    intent_text = read_file(project_dir / ".ralph" / "intent.md")

    fr_entries = tuple(_parse_fr_entries(requirements_text))
    commitment_ids = tuple(_parse_initial_commitment_ids(plan_text))
    criteria = tuple(_parse_initial_criteria(intent_text))

    return InitialSnapshot(
        functional_requirements=fr_entries,
        commitment_story_ids=commitment_ids,
        intent_criteria=criteria,
    )


def save_initial_snapshot(project_dir: Path) -> Path:
    """Save the initial snapshot to a file for later comparison."""
    snapshot = capture_initial_snapshot(project_dir)
    snapshot_path = project_dir / ".ralph" / "initial-snapshot.md"

    fr_lines = [
        f"- `{fr_id}` | title={title} | source={source}"
        for fr_id, title, source in snapshot.functional_requirements
    ] or ["- (none)"]

    commitment_lines = [f"- `{task_id}`" for task_id in snapshot.commitment_story_ids] or ["- (none)"]

    criteria_lines = [
        f"- {name} | weight={weight}"
        for name, weight in snapshot.intent_criteria
    ] or ["- (none)"]

    content = (
        "# Initial Snapshot\n\n"
        "This file captures the Ralph state immediately after init for comparison at completion.\n\n"
        "## Functional Requirements\n"
        + "\n".join(fr_lines)
        + "\n\n## Initial Commitment Pool\n"
        + "\n".join(commitment_lines)
        + "\n\n## Initial Criteria\n"
        + "\n".join(criteria_lines)
        + f"\n\n## Metadata\n"
        f"- Captured at: {datetime.now().astimezone().isoformat(timespec='seconds')}\n"
    )

    snapshot_path.write_text(content)
    return snapshot_path


def load_initial_snapshot(project_dir: Path) -> InitialSnapshot | None:
    """Load a previously saved initial snapshot."""
    snapshot_path = project_dir / ".ralph" / "initial-snapshot.md"
    if not snapshot_path.exists():
        return None

    text = read_file(snapshot_path)

    fr_entries: list[tuple[str, str, str]] = []
    for line in extract_section(text, "## Functional Requirements").splitlines():
        match = re.search(r"`(FR-[A-Za-z0-9_-]+)`\s*\|\s*title=([^|]+)\s*\|\s*source=([^|]+)", line)
        if match:
            fr_entries.append((match.group(1), match.group(2).strip(), match.group(3).strip()))

    commitment_ids: list[str] = []
    for line in extract_section(text, "## Initial Commitment Pool").splitlines():
        match = re.search(r"`([^`]+)`", line)
        if match and not line.strip().startswith("- ("):
            commitment_ids.append(match.group(1))

    criteria: list[tuple[str, float]] = []
    for line in extract_section(text, "## Initial Criteria").splitlines():
        match = re.search(r"([^|]+)\s*\|\s*weight=(-?\d+(?:\.\d+)?)", line)
        if match:
            criteria.append((match.group(1).strip(), float(match.group(2))))

    return InitialSnapshot(
        functional_requirements=tuple(fr_entries),
        commitment_story_ids=tuple(commitment_ids),
        intent_criteria=tuple(criteria),
    )


def generate_completion_report(project_dir: Path) -> CompletionReport:
    """Generate the completion comparison report from current state."""
    all_tasks, _ = parse_plan(project_dir)
    contract, _, _, _ = parse_intent(project_dir)
    run_state = parse_run_state(project_dir)

    # Load initial snapshot if available
    initial = load_initial_snapshot(project_dir)

    # Parse completed tasks
    completed_commitments: list[CompletedTask] = []
    completed_explorations: list[CompletedTask] = []

    for task in all_tasks:
        if task.status.lower() != "done":
            continue
        completed = CompletedTask(
            task_id=task.task_id,
            title=task.title,
            outcome=task.outcome,
            acceptance=task.acceptance,
            source=task.source,
            track=task.track,
        )
        if task.track == "exploration":
            completed_explorations.append(completed)
        else:
            completed_commitments.append(completed)

    # Determine FR coverage
    initial_fr_ids = {fr[0] for fr in initial.functional_requirements} if initial else set()
    covered_frs: set[str] = set()
    for task in completed_commitments:
        # Check if task source references an FR
        for fr_id in initial_fr_ids:
            if fr_id in task.source or fr_id in task.task_id:
                covered_frs.add(fr_id)

    uncovered_frs = tuple(sorted(initial_fr_ids - covered_frs))

    # Determine scope changes
    initial_commitment_ids = set(initial.commitment_story_ids) if initial else set()
    current_commitment_ids = {t.task_id for t in all_tasks if t.track == "commitment"}

    scope_additions = tuple(sorted(current_commitment_ids - initial_commitment_ids))
    scope_removals = tuple(sorted(initial_commitment_ids - current_commitment_ids))

    return CompletionReport(
        final_iteration=run_state.iteration,
        total_iterations=run_state.iteration,  # Same as final for now
        contract_utility=contract.utility(),
        initial_fr_count=len(initial.functional_requirements) if initial else 0,
        initial_commitment_count=len(initial.commitment_story_ids) if initial else 0,
        completed_commitments=tuple(completed_commitments),
        completed_explorations=tuple(completed_explorations),
        frs_covered=tuple(sorted(covered_frs)),
        frs_uncovered=uncovered_frs,
        exploration_value_delivered=0.0,  # TODO: Link to opportunity values
        exploration_count=len(completed_explorations),
        scope_additions=scope_additions,
        scope_removals=scope_removals,
    )


def render_completion_report(report: CompletionReport, project_dir: Path) -> str:
    """Render the completion report as markdown."""
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")

    # Load snapshot for detailed FR comparison
    initial = load_initial_snapshot(project_dir)

    # Build FR comparison table
    fr_comparison_lines: list[str] = []
    if initial and initial.functional_requirements:
        fr_comparison_lines.append("| FR ID | Title | Status | Delivered By |")
        fr_comparison_lines.append("|-------|-------|--------|--------------|")

        # Build a map of FR -> delivering task
        fr_to_task: dict[str, str] = {}
        for task in report.completed_commitments:
            for fr_id, _, _ in initial.functional_requirements:
                if fr_id in task.source or fr_id in task.task_id:
                    fr_to_task[fr_id] = task.task_id

        for fr_id, title, source in initial.functional_requirements:
            status = "✅ Delivered" if fr_id in report.frs_covered else "❌ Not Delivered"
            delivered_by = fr_to_task.get(fr_id, "-")
            fr_comparison_lines.append(f"| `{fr_id}` | {title[:50]} | {status} | `{delivered_by}` |")
    else:
        fr_comparison_lines.append("No functional requirements were extracted during init.")

    # Build completed commitments section
    commitment_lines: list[str] = []
    if report.completed_commitments:
        for task in report.completed_commitments:
            commitment_lines.append(f"### `{task.task_id}`\n")
            commitment_lines.append(f"- **Title**: {task.title}")
            commitment_lines.append(f"- **Outcome**: {task.outcome or '(not specified)'}")
            commitment_lines.append(f"- **Acceptance**: {task.acceptance or '(not specified)'}")
            commitment_lines.append(f"- **Source**: {task.source or '(not specified)'}")
            commitment_lines.append("")
    else:
        commitment_lines.append("No commitment tasks were completed.")

    # Build exploration/divergence section
    exploration_lines: list[str] = []
    if report.completed_explorations:
        for task in report.completed_explorations:
            exploration_lines.append(f"### `{task.task_id}`\n")
            exploration_lines.append(f"- **Title**: {task.title}")
            exploration_lines.append(f"- **Outcome**: {task.outcome or '(not specified)'}")
            exploration_lines.append(f"- **Rationale**: This was an exploration task that exceeded the baseline floor.")
            exploration_lines.append("")
    else:
        exploration_lines.append("No exploration tasks were completed.")

    # Scope changes section
    scope_lines: list[str] = []
    if report.scope_additions:
        scope_lines.append("### Added After Init")
        for task_id in report.scope_additions:
            scope_lines.append(f"- `{task_id}`")
    if report.scope_removals:
        if scope_lines:
            scope_lines.append("")
        scope_lines.append("### Removed After Init")
        for task_id in report.scope_removals:
            scope_lines.append(f"- `{task_id}`")
    if not scope_lines:
        scope_lines.append("No scope changes detected.")

    # Summary stats
    coverage_pct = (
        len(report.frs_covered) / report.initial_fr_count * 100
        if report.initial_fr_count > 0
        else 100.0
    )

    return (
        "# Completion Report\n\n"
        "This report compares the initial requirements to the delivered implementation.\n\n"
        "## Executive Summary\n\n"
        f"- **Final Iteration**: {report.final_iteration}\n"
        f"- **Contract Utility**: {report.contract_utility:.1%}\n"
        f"- **FR Coverage**: {len(report.frs_covered)}/{report.initial_fr_count} ({coverage_pct:.0f}%)\n"
        f"- **Commitments Delivered**: {len(report.completed_commitments)}\n"
        f"- **Explorations Delivered**: {len(report.completed_explorations)}\n"
        f"- **Generated At**: {timestamp}\n\n"
        "---\n\n"
        "## Functional Requirements Comparison\n\n"
        + "\n".join(fr_comparison_lines)
        + "\n\n---\n\n"
        "## Completed Commitments (Floor)\n\n"
        + "\n".join(commitment_lines)
        + "\n\n---\n\n"
        "## Completed Explorations (Divergence)\n\n"
        "These tasks were completed as exploration work that went beyond the initial floor:\n\n"
        + "\n".join(exploration_lines)
        + "\n\n---\n\n"
        "## Scope Changes\n\n"
        + "\n".join(scope_lines)
        + "\n\n---\n\n"
        "## Notes\n\n"
        "- This report was generated automatically by Ralph at completion.\n"
        "- FR coverage is determined by matching task `source=` fields to FR identifiers.\n"
        "- Exploration tasks represent divergence that was justified by graph opportunity value.\n"
        "- Scope changes are detected by comparing the final task pool to the initial snapshot.\n"
    )


def write_completion_report(project_dir: Path) -> Path | None:
    """Generate and write the completion report. Returns path if successful."""
    report = generate_completion_report(project_dir)
    content = render_completion_report(report, project_dir)
    report_path = project_dir / ".ralph" / "completion-report.md"
    report_path.write_text(content)
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Ralph completion report")
    subparsers = parser.add_subparsers(dest="command", required=True)

    snapshot_parser = subparsers.add_parser("snapshot", help="Capture initial snapshot")
    snapshot_parser.add_argument("project_dir", nargs="?", default=".")

    report_parser = subparsers.add_parser("report", help="Generate completion report")
    report_parser.add_argument("project_dir", nargs="?", default=".")

    args = parser.parse_args()
    project_dir = Path(args.project_dir).resolve()

    if args.command == "snapshot":
        path = save_initial_snapshot(project_dir)
        print(f"Wrote initial snapshot to {path}")
        return 0

    if args.command == "report":
        path = write_completion_report(project_dir)
        if path:
            print(f"Wrote completion report to {path}")
            return 0
        else:
            print("Failed to generate completion report")
            return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
