"""Capture and load per-iteration graph snapshots for dashboard time travel."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any


def _snapshot_dir(project_dir: Path) -> Path:
    return project_dir / ".ralph" / "snapshots"


def snapshot_graph(project_dir: Path, iteration: int, story_id: str = "") -> Path:
    """Save the current graph.md and plan.md state as a JSON snapshot."""
    from .dashboard import _parse_graph, _parse_plan

    graph = _parse_graph(project_dir)
    plan = _parse_plan(project_dir)

    # Capture task list with statuses
    tasks = [
        {"task_id": t["task_id"], "track": t["track"], "status": t["status"],
         "priority": t["priority"], "title": t["title"]}
        for t in plan["tasks"]
    ]

    snap: dict[str, Any] = {
        "iteration": iteration,
        "story_id": story_id,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "nodes": graph["nodes"],
        "edges": graph["edges"],
        "opportunities": graph["opportunities"],
        "promoted": graph["promoted"],
        "snapshot": graph["snapshot"],
        "stats": graph["stats"],
        "tasks": tasks,
    }

    out_dir = _snapshot_dir(project_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"graph-iter-{iteration}.json"
    out_path.write_text(json.dumps(snap, indent=2))
    return out_path


def load_snapshot(project_dir: Path, iteration: int) -> dict[str, Any] | None:
    """Load a specific iteration's graph snapshot."""
    path = _snapshot_dir(project_dir) / f"graph-iter-{iteration}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, KeyError):
        return None


def list_snapshots(project_dir: Path) -> list[dict[str, Any]]:
    """Return an index of available snapshots with metadata."""
    d = _snapshot_dir(project_dir)
    if not d.exists():
        return []
    result: list[dict[str, Any]] = []
    for path in sorted(d.glob("graph-iter-*.json")):
        try:
            data = json.loads(path.read_text())
            result.append({
                "iteration": data.get("iteration", 0),
                "story_id": data.get("story_id", ""),
                "timestamp": data.get("timestamp", ""),
                "node_count": len(data.get("nodes", [])),
                "edge_count": len(data.get("edges", [])),
                "opportunity_count": len(data.get("opportunities", [])),
            })
        except (json.JSONDecodeError, KeyError):
            continue
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Ralph graph snapshot utility")
    sub = parser.add_subparsers(dest="command")

    snap = sub.add_parser("snapshot", help="Capture current graph state")
    snap.add_argument("project_dir")
    snap.add_argument("iteration", type=int)
    snap.add_argument("story_id", nargs="?", default="")

    ls = sub.add_parser("list", help="List available snapshots")
    ls.add_argument("project_dir")

    show = sub.add_parser("show", help="Show a specific snapshot")
    show.add_argument("project_dir")
    show.add_argument("iteration", type=int)

    args = parser.parse_args()

    if args.command == "snapshot":
        path = snapshot_graph(Path(args.project_dir), args.iteration, args.story_id)
        print(f"Snapshot saved: {path}")
    elif args.command == "list":
        for s in list_snapshots(Path(args.project_dir)):
            print(f"iter {s['iteration']} | {s['story_id']} | {s['node_count']} nodes | {s['timestamp']}")
    elif args.command == "show":
        data = load_snapshot(Path(args.project_dir), args.iteration)
        if data:
            print(json.dumps(data, indent=2))
        else:
            print(f"No snapshot for iteration {args.iteration}")
            return 1
    else:
        parser.print_help()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
