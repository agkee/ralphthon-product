from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

from .markdown_utils import extract_section


CANDIDATE_NAMES = ("prd", "spec", "requirements")
PREFERRED_PRD_NAMES = ("PRD.md", "prd.md")
IGNORED_DIRS = {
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

SECTION_MAP = (
    ("## Product Summary", ("## Product Summary",), 12),
    ("## Product Goals", ("## Product Goals",), 10),
    ("## Non-Goals", ("## Non-Goals", "## Non-Goals for V1"), 12),
    ("## Launch Decisions", ("## V1 Delivery Decision", "## Resolved Launch Decisions"), 18),
    ("## Product Principles", ("## Product Principles",), 12),
    ("## UX and Interface Notes", ("## UX Vision", "## Responsive Design", "## Accessibility", "## Usability and UX Quality"), 14),
    ("## V1 Scope", ("## V1 Scope",), 20),
    ("## Core User Flow", ("## Core User Flow",), 16),
    ("## Information Architecture", ("## Information Architecture", "## Workspace Definition"), 14),
    ("## Non-Functional Requirements", ("## Non-Functional Requirements",), 18),
    ("## AI System Notes", ("## AI System Design",), 14),
)


@dataclass(frozen=True)
class FunctionalRequirement:
    requirement_id: str
    title: str
    summary: str
    source_file: str


def _candidate_spec_files(project_dir: Path) -> list[Path]:
    files: list[Path] = []
    for path in project_dir.rglob("*"):
        if not path.is_file():
            continue
        if any(part in IGNORED_DIRS for part in path.parts):
            continue
        lowered = path.name.lower()
        if path.suffix.lower() not in {".md", ".txt"}:
            continue
        if any(token in lowered for token in CANDIDATE_NAMES):
            files.append(path)
    return sorted(files, key=lambda path: (0 if path.name in PREFERRED_PRD_NAMES else 1, str(path.relative_to(project_dir)).lower()))


def _clean_line(line: str) -> str:
    return re.sub(r"\s+", " ", line.strip()).strip("- ").strip()


def _summary_lines(body: str, *, limit: int = 12) -> list[str]:
    lines: list[str] = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("### "):
            continue
        if re.match(r"^[-*]\s+", line) or re.match(r"^\d+\.\s+", line):
            cleaned = _clean_line(line)
            if cleaned:
                lines.append(cleaned)
        elif not line.startswith("#"):
            cleaned = _clean_line(line)
            if cleaned:
                lines.append(cleaned)
        if len(lines) >= limit:
            break
    return lines


def _extract_functional_requirements_from_text(text: str, source_file: str) -> list[FunctionalRequirement]:
    section = extract_section(text, "## Functional Requirements")
    if not section:
        return []

    matches = list(
        re.finditer(
            r"^(?:###\s+|[-*]\s+|\d+\.\s+)?`?(FR-[A-Za-z0-9_-]+)`?(?:\s*[:\-]\s*|\s+)([^\n]+)$",
            section,
            re.MULTILINE,
        )
    )
    requirements: list[FunctionalRequirement] = []
    for index, match in enumerate(matches):
        requirement_id = match.group(1).strip()
        title = match.group(2).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(section)
        body = section[start:end].strip()
        summary = "; ".join(_summary_lines(body, limit=5))
        requirements.append(
            FunctionalRequirement(
                requirement_id=requirement_id,
                title=title,
                summary=summary,
                source_file=source_file,
            )
        )
    return requirements


def extract_functional_requirements(project_dir: Path) -> list[FunctionalRequirement]:
    requirements: list[FunctionalRequirement] = []
    for path in _candidate_spec_files(project_dir):
        try:
            text = path.read_text()
        except OSError:
            continue
        requirements.extend(
            _extract_functional_requirements_from_text(
                text,
                str(path.relative_to(project_dir)),
            )
        )
    return requirements


def _render_digestextract_section(
    texts: list[tuple[str, str]],
    canonical_heading: str,
    headings: tuple[str, ...],
    *,
    limit: int,
) -> str:
    lines: list[str] = []
    for source_file, text in texts:
        for heading in headings:
            body = extract_section(text, heading)
            if not body:
                continue
            for item in _summary_lines(body, limit=limit):
                lines.append(f"- {item} | source={source_file}")
    lines = list(dict.fromkeys(lines))
    if not lines:
        lines = ["- (none)"]
    return f"{canonical_heading}\n" + "\n".join(lines) + "\n"


def render_requirements_inventory(project_dir: Path) -> str:
    texts: list[tuple[str, str]] = []
    for path in _candidate_spec_files(project_dir):
        try:
            texts.append((str(path.relative_to(project_dir)), path.read_text()))
        except OSError:
            continue

    requirements: list[FunctionalRequirement] = []
    for source_file, text in texts:
        requirements.extend(_extract_functional_requirements_from_text(text, source_file))

    sources = list(dict.fromkeys(source_file for source_file, _ in texts))
    requirement_lines = ["- (none)"]
    if requirements:
        requirement_lines = [
            f"- `{requirement.requirement_id}` | title={requirement.title} | summary={requirement.summary} | source={requirement.source_file}"
            for requirement in requirements
        ]

    parts = [
        "# Requirements\n",
        "## Sources\n"
        f"- PRD or spec files scanned: {', '.join(sources) if sources else '(none found)'}\n"
        "- Extraction rule: parse `FR-*` entries under `## Functional Requirements` from heading, bullet, or numbered-list forms; additional planning context is summarized from major PRD sections\n",
    ]

    for canonical_heading, headings, limit in SECTION_MAP:
        parts.append(_render_digestextract_section(texts, canonical_heading, headings, limit=limit))

    parts.append("## Functional Requirements\n" + "\n".join(requirement_lines) + "\n")
    parts.append(
        "## Notes\n"
        "- Init should ensure every extracted FR appears in the initial commitment task pool.\n"
        "- Commitment stories should reference covered FR IDs in `source=` so coverage is auditable.\n"
        "- Use the other summarized PRD sections to carry product goals, non-goals, UX quality, IA, and non-functional constraints into intent, plan, and graph state.\n"
        "- This file is generated for planning and validation; loops do not need to load it for normal execution.\n"
    )
    return "\n".join(part.rstrip() for part in parts).rstrip() + "\n"


def write_requirements_inventory(project_dir: Path) -> Path:
    output_path = project_dir / ".ralph" / "requirements.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_requirements_inventory(project_dir))
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a Ralph PRD/spec requirements inventory")
    parser.add_argument("project_dir", nargs="?", default=".")
    args = parser.parse_args()
    output_path = write_requirements_inventory(Path(args.project_dir).resolve())
    print(f"Wrote Ralph requirements inventory to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
