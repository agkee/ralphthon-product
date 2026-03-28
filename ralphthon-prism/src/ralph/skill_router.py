from __future__ import annotations

import argparse
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .markdown_utils import bullet_lines, extract_section, read_file


@dataclass(frozen=True)
class SkillDefinition:
    name: str
    task_kind: str
    vendor_dir: Path
    keyword_patterns: tuple[str, ...]


REPO_ROOT = Path(__file__).resolve().parents[2]
VENDOR_ROOT = REPO_ROOT / "vendor-skills"
PROJECT_SKILLS_DIRNAME = "skills"

SKILL_DEFINITIONS: tuple[SkillDefinition, ...] = (
    SkillDefinition(
        name="taste-skill",
        task_kind="design",
        vendor_dir=VENDOR_ROOT / "taste-skill",
        keyword_patterns=(),
    ),
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n")


def _replaceextract_section(text: str, heading: str, body: str) -> str:
    replacement = f"{heading}\n{body.strip()}\n"
    pattern = rf"{re.escape(heading)}\n.*?(?=\n## |\Z)"
    if re.search(pattern, text, re.DOTALL):
        return re.sub(pattern, replacement.rstrip(), text, count=1, flags=re.DOTALL)
    suffix = "" if text.endswith("\n") else "\n"
    return f"{text}{suffix}\n\n{replacement}"


def _normalize_field_value(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().strip("`"))


def _definition_for_skill(skill_name: str) -> SkillDefinition | None:
    return next((definition for definition in SKILL_DEFINITIONS if definition.name == skill_name), None)


def _detect_skill(line: str) -> SkillDefinition | None:
    """Detect skill from explicit skill= field only. No keyword guessing."""
    skill_match = re.search(r"skill=([^|]+)", line)
    if not skill_match:
        return None
    skill_name = skill_match.group(1).strip()
    return _definition_for_skill(skill_name)


def _set_field(line: str, field: str, value: str) -> str:
    sanitized = _normalize_field_value(value)
    if re.search(rf"\b{re.escape(field)}=", line):
        return re.sub(rf"{re.escape(field)}=([^|]+)", f"{field}={sanitized}", line, count=1)
    if "| test_plan=" in line:
        return line.replace("| test_plan=", f"| {field}={sanitized} | test_plan=", 1)
    return f"{line} | {field}={sanitized}"


def _sync_project_skill_files(project_dir: Path) -> list[str]:
    skills_dir = project_dir / ".ralph" / PROJECT_SKILLS_DIRNAME
    skills_dir.mkdir(parents=True, exist_ok=True)
    synced: list[str] = []
    for definition in SKILL_DEFINITIONS:
        if not definition.vendor_dir.exists():
            continue
        destination = skills_dir / definition.name
        shutil.copytree(definition.vendor_dir, destination, dirs_exist_ok=True)
        synced.append(definition.name)
    return synced


def _sync_plan_task_skills(project_dir: Path) -> None:
    plan_path = project_dir / ".ralph" / "plan.md"
    text = read_file(plan_path)
    if not text:
        return

    changed = False
    for heading in ("## Commitment Task Pool", "## Exploration Task Pool"):
        lines = bullet_lines(extract_section(text, heading))
        rewritten: list[str] = []
        for line in lines:
            if line.lower() in {"- (none)", "- none"} or not line.startswith("- ["):
                rewritten.append(line)
                continue

            skill_match = re.search(r"skill=([^|]+)", line)
            kind_match = re.search(r"kind=([^|]+)", line)
            definition = _definition_for_skill(skill_match.group(1).strip()) if skill_match else None

            original = line
            if definition:
                line = _set_field(line, "kind", definition.task_kind)
                line = _set_field(line, "skill", definition.name)
            elif skill_match and not kind_match:
                line = _set_field(line, "kind", "task")

            if line != original:
                changed = True
            rewritten.append(line)

        if rewritten:
            text = _replaceextract_section(text, heading, "\n".join(rewritten))

    if changed:
        _write(plan_path, text)


def sync_project_skills(project_dir: Path) -> list[str]:
    synced = _sync_project_skill_files(project_dir)
    _sync_plan_task_skills(project_dir)
    return synced


def skill_file_for_project(project_dir: Path, skill_name: str) -> Path:
    return project_dir / ".ralph" / PROJECT_SKILLS_DIRNAME / skill_name / "SKILL.md"


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Ralph vendor skills into project state and annotate task skill fields")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()
    project_dir = Path(args.project_dir).resolve()
    synced = sync_project_skills(project_dir)
    if synced:
        print(f"Synchronized Ralph skills for {project_dir / '.ralph'}: {', '.join(sorted(synced))}")
    else:
        print(f"No vendor skills were synchronized for {project_dir / '.ralph'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
