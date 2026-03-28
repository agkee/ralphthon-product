from __future__ import annotations

import argparse
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


LOADED_ENV_FILES = (".env.ralph", ".env.local", ".env")
INFERRED_ENV_FILES = (
    ".env.example",
    ".env.sample",
    ".env.template",
    ".env.defaults",
    ".env.dist",
)
IGNORED_DIRECTORIES = {
    ".git",
    ".hg",
    ".svn",
    ".ralph",
    "node_modules",
    "dist",
    "build",
    ".next",
    ".turbo",
    ".cache",
    ".venv",
    "venv",
    "__pycache__",
    "coverage",
}
MAX_SCAN_BYTES = 512_000
ENV_PATTERNS = (
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"process\.env\[['\"]([A-Z][A-Z0-9_]+)['\"]\]"),
    re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.getenv\(['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"os\.environ\[['\"]([A-Z][A-Z0-9_]+)['\"]\]"),
    re.compile(r"getenv\(['\"]([A-Z][A-Z0-9_]+)['\"]"),
    re.compile(r"Deno\.env\.get\(['\"]([A-Z][A-Z0-9_]+)['\"]"),
)


def _parse_dotenv_keys(path: Path) -> list[str]:
    keys: list[str] = []
    try:
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[len("export ") :].strip()
            match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", line)
            if match:
                keys.append(match.group(1))
    except OSError:
        return []
    return keys


def _is_probably_text(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            chunk = handle.read(2048)
    except OSError:
        return False
    return b"\0" not in chunk


def _iter_project_files(project_dir: Path) -> list[Path]:
    files: list[Path] = []
    for root, dirnames, filenames in os.walk(project_dir):
        dirnames[:] = [name for name in dirnames if name not in IGNORED_DIRECTORIES]
        root_path = Path(root)
        for filename in filenames:
            path = root_path / filename
            if path.name.startswith(".env") and path.name not in INFERRED_ENV_FILES:
                continue
            try:
                if path.stat().st_size > MAX_SCAN_BYTES:
                    continue
            except OSError:
                continue
            if _is_probably_text(path):
                files.append(path)
    return files


def _infer_required_variables(project_dir: Path) -> dict[str, set[str]]:
    inferred: dict[str, set[str]] = defaultdict(set)

    for filename in INFERRED_ENV_FILES:
        path = project_dir / filename
        if not path.exists():
            continue
        for key in _parse_dotenv_keys(path):
            inferred[key].add(filename)

    for path in _iter_project_files(project_dir):
        rel_path = path.relative_to(project_dir)
        try:
            text = path.read_text()
        except OSError:
            continue
        for pattern in ENV_PATTERNS:
            for match in pattern.findall(text):
                inferred[match].add(str(rel_path))

    return dict(inferred)


def _collect_available_variables(project_dir: Path, inferred: dict[str, set[str]]) -> dict[str, set[str]]:
    available: dict[str, set[str]] = defaultdict(set)
    for filename in LOADED_ENV_FILES:
        path = project_dir / filename
        if not path.exists():
            continue
        for key in _parse_dotenv_keys(path):
            available[key].add(filename)

    for key in inferred:
        if key in os.environ and key not in available:
            available[key].add("shell environment")

    return dict(available)


def render_environment_inventory(project_dir: Path) -> str:
    inferred = _infer_required_variables(project_dir)
    available = _collect_available_variables(project_dir, inferred)
    loaded_env_files = [name for name in LOADED_ENV_FILES if (project_dir / name).exists()]
    missing = {key: sources for key, sources in inferred.items() if key not in available}

    available_lines = ["- (none)"]
    if available:
        available_lines = [
            f"- `{key}` | source={', '.join(sorted(sources))} | status=available | notes="
            for key, sources in sorted(available.items())
        ]

    inferred_lines = ["- (none)"]
    if inferred:
        inferred_lines = [
            f"- `{key}` | required_by={', '.join(sorted(sources))} | status={'available' if key in available else 'missing'} | notes="
            for key, sources in sorted(inferred.items())
        ]

    missing_lines = ["- (none)"]
    if missing:
        missing_lines = [
            f"- `{key}` | required_by={', '.join(sorted(sources))} | notes="
            for key, sources in sorted(missing.items())
        ]

    inferred_sources = sorted({source for sources in inferred.values() for source in sources})
    generated_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    return (
        "# Environment\n\n"
        "## Sources\n"
        f"- Loaded env files: {', '.join(loaded_env_files) if loaded_env_files else '(none)'}\n"
        f"- Inventory generated from: {', '.join(inferred_sources) if inferred_sources else 'repo scan found no explicit env references'}\n"
        f"- Generated at: {generated_at}\n"
        "- Secret values stored in Ralph state: no\n\n"
        "## Available Variables\n"
        f"{chr(10).join(available_lines)}\n\n"
        "## Inferred Required Variables\n"
        f"{chr(10).join(inferred_lines)}\n\n"
        "## Missing Variables\n"
        f"{chr(10).join(missing_lines)}\n\n"
        "## Notes\n"
        "- Use `.env.ralph` for project secrets Ralph should load during init and execution.\n"
        "- Do not copy secret values into `.ralph/` files; record variable names and readiness only.\n"
        "- If a required variable is missing, Ralph should treat it as missing context and reflect that in intent, plan, graph, or run-state notes.\n"
    )


def write_environment_inventory(project_dir: Path) -> Path:
    ralph_dir = project_dir / ".ralph"
    ralph_dir.mkdir(parents=True, exist_ok=True)
    output_path = ralph_dir / "environment.md"
    output_path.write_text(render_environment_inventory(project_dir))
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Ralph environment readiness inventory")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()
    output_path = write_environment_inventory(Path(args.project_dir).resolve())
    print(f"Wrote Ralph environment inventory to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
