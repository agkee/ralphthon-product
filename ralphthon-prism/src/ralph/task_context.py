from __future__ import annotations

import argparse
from pathlib import Path

from .evaluator import evaluate_project, parse_missing_environment_variables, parse_plan, parse_run_state
from .skill_router import skill_file_for_project


def build_current_task_markdown(project_dir: Path) -> str:
    evaluation = evaluate_project(project_dir)
    tasks, pending_tasks = parse_plan(project_dir)
    run_state = parse_run_state(project_dir)

    selected_task_id = run_state.selected_story or evaluation.next_task_id
    selection_source = "run-state selected story" if run_state.selected_story else "live evaluator recommendation"
    task = next((item for item in tasks if item.task_id == selected_task_id), None)
    skill_name = task.skill if task else ""
    skill_file = skill_file_for_project(project_dir, skill_name) if skill_name else None
    skill_file_text = str(skill_file.relative_to(project_dir)) if skill_file and skill_file.exists() else ""

    pending_commitment = len([item for item in pending_tasks if item.track == "commitment"])
    pending_exploration = len([item for item in pending_tasks if item.track == "exploration"])
    blockers = "\n".join(f"- {blocker}" for blocker in evaluation.done_blockers) or "- none"

    # Environment summary (avoid loading full environment.md in agent context)
    missing_env = parse_missing_environment_variables(project_dir)
    env_status = "ready" if not missing_env else "missing_variables"
    missing_env_text = "\n".join(f"- `{name}`" for name in missing_env) or "- (none)"

    # Verification state from run-state (avoid loading full run-state.md in agent context)
    verification_lines = []
    for label, value in run_state.verification.items():
        display_label = label.replace("_", " ").replace("  ", "/").title()
        if value:
            verification_lines.append(f"- {display_label}: {value}")

    return (
        "# Current Task\n\n"
        "## Summary\n"
        f"- Iteration: {run_state.iteration}\n"
        f"- Selected story: `{selected_task_id}`\n"
        f"- Track: {task.track if task else evaluation.next_task_track}\n"
        f"- Selection source: {selection_source}\n"
        f"- Reason: {run_state.reason or 'Use the current top-priority live recommendation'}\n\n"
        "## Task Detail\n"
        f"- Title: {task.title if task else ''}\n"
        f"- Kind: {task.kind if task else ''}\n"
        f"- Skill: {skill_name}\n"
        f"- Skill file: {skill_file_text}\n"
        f"- Outcome: {task.outcome if task else ''}\n"
        f"- Acceptance: {task.acceptance if task else ''}\n"
        f"- Source: {task.source if task else ''}\n"
        f"- Test plan: {task.test_plan if task else ''}\n"
        f"- Rationale: {task.rationale if task else ''}\n"
        f"- Size: {int(task.size) if task else int(evaluation.next_task_size)}\n\n"
        "## Live Context\n"
        f"- Contract utility: {evaluation.contract_utility:.3f}\n"
        f"- Divergence threshold: {evaluation.divergence_threshold:.3f}\n"
        f"- Opportunity pressure: {evaluation.opportunity_pressure:.3f}\n"
        f"- Remaining graph value: {evaluation.remaining_graph_value:.3f}\n"
        f"- Top opportunity: `{evaluation.top_opportunity_id}`\n"
        f"- Stable loops: {evaluation.stable_loops}\n"
        f"- Baseline floor satisfied: {'true' if evaluation.baseline_floor_satisfied else 'false'}\n"
        f"- Original spec complete: {'true' if evaluation.original_spec_complete else 'false'}\n"
        f"- Done: {'true' if evaluation.done else 'false'}\n\n"
        "## Pending Pool Summary\n"
        f"- Pending commitment tasks: {pending_commitment}\n"
        f"- Pending exploration tasks: {pending_exploration}\n\n"
        "## Environment\n"
        f"- Status: {env_status}\n"
        f"### Missing Variables\n"
        f"{missing_env_text}\n\n"
        "## Done Blockers\n"
        f"{blockers}\n"
    )


def write_current_task_context(project_dir: Path) -> Path:
    output_path = project_dir / ".ralph" / "current-task.md"
    output_path.write_text(build_current_task_markdown(project_dir))
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a minimal Ralph current-task brief for loop execution")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()
    output_path = write_current_task_context(Path(args.project_dir).resolve())
    print(f"Wrote Ralph current task brief to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
