from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


IGNORED_DIRS = {".git", ".ralph", "__pycache__"}


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_project(project_dir: Path) -> dict[str, str]:
    snapshot: dict[str, str] = {}
    for path in sorted(project_dir.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(project_dir)
        if any(part in IGNORED_DIRS for part in relative.parts):
            continue
        snapshot[str(relative)] = _hash_file(path)
    return snapshot


def write_snapshot(project_dir: Path, output_path: Path) -> None:
    output_path.write_text(json.dumps(snapshot_project(project_dir), indent=2, sort_keys=True))


def compare_snapshot(project_dir: Path, snapshot_path: Path) -> list[str]:
    before = json.loads(snapshot_path.read_text())
    after = snapshot_project(project_dir)
    try:
        snapshot_relative = str(snapshot_path.resolve().relative_to(project_dir.resolve()))
        before.pop(snapshot_relative, None)
        after.pop(snapshot_relative, None)
    except ValueError:
        pass
    changed: list[str] = []
    for relative_path in sorted(set(before) | set(after)):
        if before.get(relative_path) != after.get(relative_path):
            changed.append(relative_path)
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description="Snapshot and compare init-time project changes outside .ralph")
    subparsers = parser.add_subparsers(dest="command", required=True)

    snapshot_parser = subparsers.add_parser("snapshot")
    snapshot_parser.add_argument("project_dir")
    snapshot_parser.add_argument("output_path")

    compare_parser = subparsers.add_parser("compare")
    compare_parser.add_argument("project_dir")
    compare_parser.add_argument("snapshot_path")

    args = parser.parse_args()

    if args.command == "snapshot":
        write_snapshot(Path(args.project_dir).resolve(), Path(args.output_path).resolve())
        return 0

    changed = compare_snapshot(Path(args.project_dir).resolve(), Path(args.snapshot_path).resolve())
    if not changed:
        return 0

    for path in changed:
        print(path)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
