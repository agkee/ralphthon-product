from __future__ import annotations

import argparse
import re
from pathlib import Path

from .evaluator import EvaluationResult, evaluate_project
from .markdown_utils import extract_section, read_file


def _replace_line(body: str, label: str, value: str) -> str:
    pattern = rf"^- {re.escape(label)}:.*$"
    replacement = f"- {label}: {value}"
    if re.search(pattern, body, re.MULTILINE):
        return re.sub(pattern, replacement, body, count=1, flags=re.MULTILINE)
    return f"{body.rstrip()}\n{replacement}".strip()


def _replaceextract_section(text: str, heading: str, body: str) -> str:
    replacement = f"{heading}\n{body.strip()}\n"
    pattern = rf"{re.escape(heading)}\n.*?(?=\n## |\Z)"
    if re.search(pattern, text, re.DOTALL):
        return re.sub(pattern, replacement.rstrip(), text, count=1, flags=re.DOTALL)
    suffix = "" if text.endswith("\n") else "\n"
    return f"{text}{suffix}\n{replacement}"


def sync_run_state(project_dir: Path, *, evaluation_result: EvaluationResult | None = None) -> Path:
    """Sync derived run-state fields from a pre-computed evaluation result.

    Accepts an optional evaluation_result to avoid double-computing the evaluator.
    Falls back to evaluate_project() if no result is provided.
    """
    run_state_path = project_dir / ".ralph" / "run-state.md"
    text = read_file(run_state_path)
    if not text:
        return run_state_path

    result = evaluation_result or evaluate_project(project_dir)

    metrics = extract_section(text, "## Metrics")
    metrics = _replace_line(metrics, "Contract utility", f"{result.contract_utility:.3f}")
    metrics = _replace_line(metrics, "Opportunity pressure", f"{result.opportunity_pressure:.3f}")
    metrics = _replace_line(metrics, "Remaining graph value", f"{result.remaining_graph_value:.3f}")
    metrics = _replace_line(metrics, "Divergence threshold", f"{result.divergence_threshold:.3f}")
    text = _replaceextract_section(text, "## Metrics", metrics)

    decisions = extract_section(text, "## Decisions")
    top_opportunity = f"`{result.top_opportunity_id}`" if result.top_opportunity_id else "(none)"
    next_task = f"`{result.next_task_id}`" if result.next_task_id else "(none)"
    decisions = _replace_line(decisions, "Top opportunity", top_opportunity)
    decisions = _replace_line(decisions, "Next task", next_task)
    decisions = _replace_line(decisions, "Next task track", result.next_task_track or "")
    text = _replaceextract_section(text, "## Decisions", decisions)

    completion = extract_section(text, "## Completion")
    completion = _replace_line(completion, "Stable loops", str(result.stable_loops))
    completion = _replace_line(completion, "Baseline floor satisfied", "true" if result.baseline_floor_satisfied else "false")
    completion = _replace_line(completion, "Original spec complete", "true" if result.original_spec_complete else "false")
    completion = _replace_line(completion, "Done", "true" if result.done else "false")
    text = _replaceextract_section(text, "## Completion", completion)

    run_state_path.write_text(text.rstrip() + "\n")
    return run_state_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync derived Ralph run-state fields from the live evaluator")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()
    output_path = sync_run_state(Path(args.project_dir).resolve())
    print(f"Synchronized derived run-state fields in {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
