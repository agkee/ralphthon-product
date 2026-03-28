from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path

RALPH_GITIGNORE_HEADER = "# Ralph managed ignores"
RALPH_GITIGNORE_LINES = (
    ".env",
    ".env.local",
    ".env.ralph",
    "__pycache__/",
    "*.pyc",
)


def progress_path(project_dir: Path) -> Path:
    return project_dir / "progress.txt"


def ensure_gitignore(project_dir: Path) -> bool:
    gitignore_path = project_dir / ".gitignore"
    existing = gitignore_path.read_text() if gitignore_path.exists() else ""
    lines = existing.splitlines()

    missing = [line for line in RALPH_GITIGNORE_LINES if line not in lines]
    if not missing:
        return False

    updated_lines = list(lines)
    if updated_lines and updated_lines[-1].strip():
        updated_lines.append("")
    if RALPH_GITIGNORE_HEADER not in updated_lines:
        updated_lines.append(RALPH_GITIGNORE_HEADER)
    updated_lines.extend(missing)
    gitignore_path.write_text("\n".join(updated_lines).rstrip() + "\n")
    return True


def ensure_progress_file(project_dir: Path) -> bool:
    path = progress_path(project_dir)
    if path.exists():
        return False
    path.write_text("Ralph progress log\n")
    return True


def ensure_project_tracking(project_dir: Path) -> list[str]:
    actions: list[str] = []
    if ensure_gitignore(project_dir):
        actions.append("updated .gitignore")
    if ensure_progress_file(project_dir):
        actions.append("created progress.txt")
    return actions


def append_progress(project_dir: Path, message: str) -> None:
    ensure_progress_file(project_dir)
    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    path = progress_path(project_dir)
    with path.open("a") as handle:
        handle.write(f"{timestamp} {message}\n")


def _tokenize(value: str) -> str:
    token = re.sub(r"[^A-Za-z0-9._:/-]+", "_", value.strip())
    token = re.sub(r"_+", "_", token).strip("_")
    return token or "none"


def _append_structured_event(project_dir: Path, event: str, fields: dict[str, str | int | float | None]) -> None:
    tokens = [event]
    for key, value in fields.items():
        if value is None:
            continue
        if isinstance(value, float):
            rendered = f"{value:.3f}"
        else:
            rendered = str(value)
        if not rendered:
            continue
        tokens.append(f"{key}={_tokenize(rendered)}")
    append_progress(project_dir, " ".join(tokens))


def _read_number(label: str, text: str) -> str:
    match = re.search(rf"- {re.escape(label)}:\s*(-?\d+(?:\.\d+)?)", text)
    return match.group(1) if match else ""


def _read_boolean(label: str, text: str) -> str:
    match = re.search(rf"- {re.escape(label)}:\s*(true|false)", text, re.IGNORECASE)
    return match.group(1).lower() if match else ""


def _read_text_value(label: str, text: str) -> str:
    match = re.search(rf"- {re.escape(label)}:\s*([^\n]+)", text)
    return match.group(1).strip().strip("`") if match else ""


def note_init_start(project_dir: Path) -> None:
    _append_structured_event(project_dir, "init_start", {"status": "started"})


def note_init_stage(project_dir: Path, phase: str, status: str, note: str) -> None:
    _append_structured_event(
        project_dir,
        "init_stage",
        {
            "phase": phase,
            "status": status,
            "note": note,
        },
    )


def note_init_complete(project_dir: Path) -> None:
    run_state_path = project_dir / ".ralph" / "run-state.md"
    evaluator_path = project_dir / ".ralph" / "evaluator.md"
    run_state_text = run_state_path.read_text() if run_state_path.exists() else ""
    evaluator_text = evaluator_path.read_text() if evaluator_path.exists() else ""

    next_task = _read_text_value("Next task", run_state_text)
    top_opportunity = _read_text_value("Top opportunity", run_state_text)
    contract = _read_number("Contract utility", evaluator_text) or _read_number("Contract utility", run_state_text)
    pressure = _read_number("Opportunity pressure", evaluator_text) or _read_number("Opportunity pressure", run_state_text)
    remaining = _read_number("Remaining graph value", evaluator_text) or _read_number("Remaining graph value", run_state_text)

    _append_structured_event(
        project_dir,
        "init_end",
        {
            "status": "completed",
            "next_task": next_task,
            "top_opportunity": top_opportunity,
            "contract": contract or None,
            "pressure": pressure or None,
            "remaining": remaining or None,
        },
    )
    summary_parts = ["initialized Ralph state"]
    if next_task:
        summary_parts.append(f"next_task={next_task}")
    if top_opportunity:
        summary_parts.append(f"top_opportunity={top_opportunity}")
    if contract:
        summary_parts.append(f"contract={contract}")
    if pressure:
        summary_parts.append(f"pressure={pressure}")
    if remaining:
        summary_parts.append(f"remaining={remaining}")
    append_progress(project_dir, " ".join(summary_parts))


def note_init(project_dir: Path) -> None:
    note_init_complete(project_dir)


def note_iteration(project_dir: Path) -> None:
    run_state_path = project_dir / ".ralph" / "run-state.md"
    if not run_state_path.exists():
        append_progress(project_dir, "completed Ralph iteration")
        return

    text = run_state_path.read_text()
    evaluator_text = (project_dir / ".ralph" / "evaluator.md").read_text() if (project_dir / ".ralph" / "evaluator.md").exists() else ""
    iteration_match = re.search(r"- Iteration:\s*(\d+)", text)
    story_match = re.search(r"- Selected story:\s*`?([^`\n]+)?`?", text)
    done_match = re.search(r"- Done:\s*(true|false)", text)

    iteration = iteration_match.group(1) if iteration_match else "?"
    story = (story_match.group(1).strip() if story_match and story_match.group(1) else "").strip()
    done = done_match.group(1) if done_match else "false"
    contract = _read_number("Contract utility", evaluator_text)
    pressure = _read_number("Opportunity pressure", evaluator_text)
    remaining = _read_number("Remaining graph value", evaluator_text)
    divergence = _read_number("Divergence threshold", evaluator_text)
    stable_candidate = _read_boolean("Stable candidate", evaluator_text)

    extras = []
    if contract:
        extras.append(f"contract={contract}")
    if pressure:
        extras.append(f"pressure={pressure}")
    if remaining:
        extras.append(f"remaining={remaining}")
    if divergence:
        extras.append(f"divergence={divergence}")
    if stable_candidate:
        extras.append(f"stable_candidate={stable_candidate}")
    extra_text = f" {' '.join(extras)}" if extras else ""

    if story:
        append_progress(project_dir, f"iteration {iteration} story={story} done={done}{extra_text}")
    else:
        append_progress(project_dir, f"iteration {iteration} done={done}{extra_text}")


def note_loop_start(project_dir: Path, iteration: int, pass_index: int, total_passes: int) -> None:
    _append_structured_event(
        project_dir,
        "loop_start",
        {
            "iteration": iteration,
            "pass": pass_index,
            "total_passes": total_passes,
        },
    )


def note_loop_stage(project_dir: Path, iteration: int, phase: str, status: str, note: str, duration_seconds: float | None = None) -> None:
    _append_structured_event(
        project_dir,
        "loop_stage",
        {
            "iteration": iteration,
            "phase": phase,
            "status": status,
            "note": note,
            "duration_seconds": duration_seconds,
        },
    )


def note_loop_end(
    project_dir: Path,
    iteration: int,
    pass_index: int,
    total_passes: int,
    duration_seconds: float,
    result: str,
    story: str = "",
) -> None:
    _append_structured_event(
        project_dir,
        "loop_end",
        {
            "iteration": iteration,
            "pass": pass_index,
            "total_passes": total_passes,
            "duration_seconds": duration_seconds,
            "result": result,
            "story": story,
        },
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Track Ralph progress in progress.txt")
    subparsers = parser.add_subparsers(dest="command", required=True)

    ensure_parser = subparsers.add_parser("ensure")
    ensure_parser.add_argument("project_dir")

    init_parser = subparsers.add_parser("note-init")
    init_parser.add_argument("project_dir")

    init_start_parser = subparsers.add_parser("note-init-start")
    init_start_parser.add_argument("project_dir")

    init_stage_parser = subparsers.add_parser("note-init-stage")
    init_stage_parser.add_argument("project_dir")
    init_stage_parser.add_argument("phase")
    init_stage_parser.add_argument("status")
    init_stage_parser.add_argument("note")

    init_complete_parser = subparsers.add_parser("note-init-complete")
    init_complete_parser.add_argument("project_dir")

    iteration_parser = subparsers.add_parser("note-iteration")
    iteration_parser.add_argument("project_dir")

    loop_start_parser = subparsers.add_parser("note-loop-start")
    loop_start_parser.add_argument("project_dir")
    loop_start_parser.add_argument("iteration", type=int)
    loop_start_parser.add_argument("pass_index", type=int)
    loop_start_parser.add_argument("total_passes", type=int)

    loop_stage_parser = subparsers.add_parser("note-loop-stage")
    loop_stage_parser.add_argument("project_dir")
    loop_stage_parser.add_argument("iteration", type=int)
    loop_stage_parser.add_argument("phase")
    loop_stage_parser.add_argument("status")
    loop_stage_parser.add_argument("note")
    loop_stage_parser.add_argument("duration_seconds", nargs="?", type=float)

    loop_end_parser = subparsers.add_parser("note-loop-end")
    loop_end_parser.add_argument("project_dir")
    loop_end_parser.add_argument("iteration", type=int)
    loop_end_parser.add_argument("pass_index", type=int)
    loop_end_parser.add_argument("total_passes", type=int)
    loop_end_parser.add_argument("duration_seconds", type=float)
    loop_end_parser.add_argument("result")
    loop_end_parser.add_argument("story", nargs="?", default="")

    note_parser = subparsers.add_parser("note")
    note_parser.add_argument("project_dir")
    note_parser.add_argument("message")

    args = parser.parse_args()
    project_dir = Path(args.project_dir).resolve()

    if args.command == "ensure":
        actions = ensure_project_tracking(project_dir)
        print(", ".join(actions) if actions else "project tracking already ready")
        return 0
    if args.command == "note-init":
        note_init(project_dir)
        return 0
    if args.command == "note-init-start":
        note_init_start(project_dir)
        return 0
    if args.command == "note-init-stage":
        note_init_stage(project_dir, args.phase, args.status, args.note)
        return 0
    if args.command == "note-init-complete":
        note_init_complete(project_dir)
        return 0
    if args.command == "note-iteration":
        note_iteration(project_dir)
        return 0
    if args.command == "note-loop-start":
        note_loop_start(project_dir, args.iteration, args.pass_index, args.total_passes)
        return 0
    if args.command == "note-loop-stage":
        note_loop_stage(project_dir, args.iteration, args.phase, args.status, args.note, args.duration_seconds)
        return 0
    if args.command == "note-loop-end":
        note_loop_end(
            project_dir,
            args.iteration,
            args.pass_index,
            args.total_passes,
            args.duration_seconds,
            args.result,
            args.story,
        )
        return 0

    append_progress(project_dir, args.message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
