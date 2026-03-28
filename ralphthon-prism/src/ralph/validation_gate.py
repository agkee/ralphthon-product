from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from .evaluator import evaluate_project, render_evaluator_markdown
from .graph_compactor import compact_graph
from .markdown_utils import read_file, extract_section, text_after
from .requirements_sync import sync_requirements
from .run_state_sync import sync_run_state
from .skill_router import sync_project_skills
from .state_repair import repair_project_state
from .state_validator import ValidationIssue, validate_project
from .task_context import write_current_task_context


@dataclass(frozen=True)
class ValidationGateResult:
    valid: bool
    issues: tuple[ValidationIssue, ...]
    evaluator_path: Path


def _replace_section(text: str, heading: str, body: str) -> str:
    replacement = f"{heading}\n{body.strip()}\n"
    pattern = rf"{re.escape(heading)}\n.*?(?=\n## |\Z)"
    if re.search(pattern, text, re.DOTALL):
        return re.sub(pattern, replacement.rstrip(), text, count=1, flags=re.DOTALL)
    suffix = "" if text.endswith("\n") else "\n"
    return f"{text}{suffix}\n{replacement}"


def _replace_line(body: str, label: str, value: str) -> str:
    pattern = rf"^- {re.escape(label)}:.*$"
    replacement = f"- {label}: {value}"
    if re.search(pattern, body, re.MULTILINE):
        return re.sub(pattern, replacement, body, count=1, flags=re.MULTILINE)
    return f"{body.rstrip()}\n{replacement}".strip()


def _clear_stale_selected_story(project_dir: Path) -> bool:
    run_state_path = project_dir / ".ralph" / "run-state.md"
    text = read_file(run_state_path)
    if not text:
        return False

    current = extract_section(text, "## Current")
    verification = extract_section(text, "## Verification")
    selected_story = text_after("Selected story", current).strip().strip("`")
    verification_commands = text_after("Verification commands", verification)

    if not selected_story or selected_story.lower() in {"none", "(none)"}:
        return False
    if verification_commands:
        return False

    current = _replace_line(current, "Selected story", "")
    current = _replace_line(current, "Track", "")
    current = _replace_line(
        current,
        "Reason",
        "Cleared stale selected story because verification evidence was missing; use the live evaluator recommendation",
    )
    text = _replace_section(text, "## Current", current)
    run_state_path.write_text(text.rstrip() + "\n")
    return True


def reconcile_state(project_dir: Path, *, include_task_context: bool = True) -> Path:
    repair_project_state(project_dir)
    sync_requirements(project_dir)
    sync_project_skills(project_dir)
    compact_graph(project_dir)
    _clear_stale_selected_story(project_dir)

    result = evaluate_project(project_dir)
    evaluator_path = project_dir / ".ralph" / "evaluator.md"
    evaluator_path.write_text(render_evaluator_markdown(result))

    sync_run_state(project_dir, evaluation_result=result)
    if include_task_context:
        write_current_task_context(project_dir)
    return evaluator_path


def validate_reconciled_state(project_dir: Path, *, include_task_context: bool = True) -> ValidationGateResult:
    evaluator_path = reconcile_state(project_dir, include_task_context=include_task_context)
    issues = tuple(validate_project(project_dir))
    return ValidationGateResult(valid=not issues, issues=issues, evaluator_path=evaluator_path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconcile Ralph state before validating it")
    parser.add_argument("--reconcile-only", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--skip-task-context", action="store_true")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()

    if args.reconcile_only and args.validate_only:
        raise SystemExit("Choose at most one of --reconcile-only or --validate-only")

    project_dir = Path(args.project_dir).resolve()
    include_task_context = not args.skip_task_context

    if args.reconcile_only:
        evaluator_path = reconcile_state(project_dir, include_task_context=include_task_context)
        print(f"Reconciled Ralph state in {project_dir / '.ralph'} using {evaluator_path.name}")
        return 0

    if args.validate_only:
        issues = validate_project(project_dir)
        if issues:
            for issue in issues:
                print(f"{issue.path}: {issue.message}")
            return 1
        print(f"Ralph state valid in {project_dir / '.ralph'}")
        return 0

    result = validate_reconciled_state(project_dir, include_task_context=include_task_context)
    if result.issues:
        for issue in result.issues:
            print(f"{issue.path}: {issue.message}")
        return 1
    print(f"Ralph state valid in {project_dir / '.ralph'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
