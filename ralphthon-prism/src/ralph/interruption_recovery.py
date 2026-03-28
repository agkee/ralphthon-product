from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from .evaluator import evaluate_project, parse_plan, parse_run_state, render_evaluator_markdown
from .graph_compactor import compact_graph
from .progress_tracker import append_progress, note_loop_end, progress_path
from .requirements_sync import sync_requirements
from .run_state_sync import sync_run_state
from .skill_router import sync_project_skills
from .state_repair import repair_project_state
from .markdown_utils import extract_section, read_file
from .task_context import write_current_task_context


@dataclass(frozen=True)
class InterruptedLoop:
    iteration: int
    pass_index: int
    total_passes: int
    timestamp: str


@dataclass(frozen=True)
class RecoveryResult:
    found: bool
    iteration: int = 0
    pass_index: int = 0
    total_passes: int = 0
    mode: str = ""
    resumed_story: str = ""
    next_task: str = ""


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


def detect_interrupted_loop(project_dir: Path) -> InterruptedLoop | None:
    loops: dict[int, dict[str, str | int | bool]] = {}
    for line in read_file(progress_path(project_dir)).splitlines():
        match = re.match(r"^(?P<timestamp>\S+)\s+(?P<event>loop_start|loop_end)\s+(?P<rest>.*)$", line.strip())
        if not match:
            continue
        fields = {
            field_match.group(1): field_match.group(2)
            for field_match in re.finditer(r"([a-z_]+)=([^ ]+)", match.group("rest"))
        }
        iteration = int(fields.get("iteration", "0") or 0)
        if iteration <= 0:
            continue
        entry = loops.setdefault(
            iteration,
            {
                "iteration": iteration,
                "pass_index": int(fields.get("pass", "0") or 0),
                "total_passes": int(fields.get("total_passes", "0") or 0),
                "timestamp": match.group("timestamp"),
                "ended": False,
            },
        )
        if match.group("event") == "loop_start":
            entry["pass_index"] = int(fields.get("pass", entry["pass_index"]) or 0)
            entry["total_passes"] = int(fields.get("total_passes", entry["total_passes"]) or 0)
            entry["timestamp"] = match.group("timestamp")
            entry["ended"] = False
        else:
            entry["ended"] = True

    candidates = [entry for entry in loops.values() if not entry.get("ended")]
    if not candidates:
        return None
    latest = max(candidates, key=lambda item: (int(item["iteration"]), int(item["pass_index"])))
    return InterruptedLoop(
        iteration=int(latest["iteration"]),
        pass_index=int(latest["pass_index"]),
        total_passes=int(latest["total_passes"]),
        timestamp=str(latest["timestamp"]),
    )


def _normalize_run_state_after_interrupt(project_dir: Path, *, interrupted_iteration: int, mode: str) -> str:
    run_state_path = project_dir / ".ralph" / "run-state.md"
    text = read_file(run_state_path)
    if not text:
        return ""

    current = extract_section(text, "## Current")
    iteration_match = re.search(r"- Iteration:\s*(\d+)", current)
    current_iteration = int(iteration_match.group(1)) if iteration_match else 0
    if current_iteration < interrupted_iteration:
        current = _replace_line(current, "Iteration", str(interrupted_iteration))

    selected_story = re.search(r"- Selected story:\s*`?([^`\n]*)`?", current)
    selected_story_value = selected_story.group(1).strip() if selected_story else ""

    task_ids = {task.task_id for task in parse_plan(project_dir)[0]}
    if mode == "reset" or (selected_story_value and selected_story_value not in task_ids):
        selected_story_value = ""
        current = _replace_line(current, "Selected story", "")
        current = _replace_line(current, "Track", "")
        current = _replace_line(current, "Reason", "Recovered after an interrupted loop; use the live evaluator recommendation")

    text = _replaceextract_section(text, "## Current", current)
    run_state_path.write_text(text.rstrip() + "\n")
    return selected_story_value


def recover_interrupted_loop(project_dir: Path, *, mode: str = "repair") -> RecoveryResult:
    interrupted = detect_interrupted_loop(project_dir)
    if interrupted is None:
        return RecoveryResult(found=False, mode=mode)

    repair_project_state(project_dir)
    sync_requirements(project_dir)
    sync_project_skills(project_dir)
    compact_graph(project_dir)
    resumed_story = _normalize_run_state_after_interrupt(project_dir, interrupted_iteration=interrupted.iteration, mode=mode)

    evaluation = evaluate_project(project_dir)
    (project_dir / ".ralph" / "evaluator.md").write_text(render_evaluator_markdown(evaluation))
    sync_run_state(project_dir)
    write_current_task_context(project_dir)

    run_state = parse_run_state(project_dir)
    next_task = evaluation.next_task_id
    note_loop_end(
        project_dir,
        interrupted.iteration,
        interrupted.pass_index,
        interrupted.total_passes,
        0.0,
        "interrupted",
        run_state.selected_story or next_task or resumed_story,
    )
    append_progress(
        project_dir,
        (
            f"recovered interrupted loop iteration={interrupted.iteration} "
            f"mode={mode} resumed_story={run_state.selected_story or resumed_story or 'none'} "
            f"next_task={next_task or 'none'}"
        ),
    )
    return RecoveryResult(
        found=True,
        iteration=interrupted.iteration,
        pass_index=interrupted.pass_index,
        total_passes=interrupted.total_passes,
        mode=mode,
        resumed_story=run_state.selected_story or resumed_story,
        next_task=next_task,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Recover Ralph state after an interrupted loop")
    parser.add_argument("project_dir", nargs="?", default=".")
    parser.add_argument("--mode", choices=("repair", "reset"), default="repair")
    args = parser.parse_args()

    project_dir = Path(args.project_dir).resolve()
    result = recover_interrupted_loop(project_dir, mode=args.mode)
    if result.found:
        resumed = result.resumed_story or "(none)"
        next_task = result.next_task or "(none)"
        print(
            f"Recovered interrupted Ralph loop {result.iteration} using mode={result.mode}; "
            f"resumed_story={resumed}; next_task={next_task}"
        )
    else:
        print("No interrupted Ralph loop detected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
