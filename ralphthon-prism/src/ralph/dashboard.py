from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .evaluator import evaluate_project, parse_intent, parse_plan, parse_run_state
from .graph_snapshots import list_snapshots, load_snapshot
from .harness import opportunity_value, resolve_confidence
from .markdown_utils import read_file, extract_section, bullet_lines, is_none_marker
from .models import ScoringWeights
from .progress_tracker import progress_path
from .state_validator import validate_project


ASSET_DIR = Path(__file__).with_name("ui")
SCORING_WEIGHTS = ScoringWeights()



def _float_after(label: str, text: str, default: float = 0.0) -> float:
    match = re.search(rf"- {re.escape(label)}:\s*(-?\d+(?:\.\d+)?)", text)
    return float(match.group(1)) if match else default


def _text_after(label: str, text: str, default: str = "") -> str:
    match = re.search(rf"- {re.escape(label)}:[ \t]*(.*)", text)
    return match.group(1).strip() if match else default


def _strip_code_ticks(value: str) -> str:
    return value.strip().strip("`")


def _normalize_reference_value(value: str, prefixes: tuple[str, ...]) -> str:
    cleaned = _strip_code_ticks(value)
    if not cleaned:
        return ""
    token_match = re.search(rf"((?:{'|'.join(re.escape(prefix) for prefix in prefixes)}):[A-Za-z0-9_-]+)", cleaned)
    if token_match:
        return token_match.group(1).strip()
    return re.sub(r"\s*\(.*$", "", cleaned).strip()


def _parse_pipe_line(line: str) -> dict[str, str]:
    parts = [part.strip() for part in line[2:].split("|")]
    data: dict[str, str] = {"raw": line}
    if parts:
        data["label"] = _strip_code_ticks(parts[0])
    for part in parts[1:]:
        if "=" in part:
            key, value = part.split("=", 1)
            data[key.strip()] = value.strip()
    return data


def _linked_task_count(opportunity_id: str, tasks: list[Any]) -> int:
    tokens = {opportunity_id.lower(), *[token for token in opportunity_id.lower().split(":") if token]}
    count = 0
    for task in tasks:
        lowered = " ".join(
            str(task.get(field, "") if isinstance(task, dict) else getattr(task, field, ""))
            for field in ("task_id", "title", "outcome", "acceptance", "source", "rationale")
        ).lower()
        if any(token in lowered for token in tokens):
            count += 1
    return count


def _parse_graph_nodes(text: str, opportunities: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    for heading, kind in (("## Goals", "goal"), ("## Constraints", "constraint"), ("## Observations", "observation")):
        for line in bullet_lines(extract_section(text, heading)):
            if is_none_marker(line):
                continue
            data = _parse_pipe_line(line)
            nodes.append({"id": data.get("label", ""), "kind": kind, "notes": data.get("notes", ""), "reason": data.get("reason", "")})
    for opportunity in opportunities:
        nodes.append(
            {
                "id": opportunity["id"],
                "kind": "opportunity",
                "notes": opportunity.get("status", ""),
                "expected_value": opportunity["expected_value"],
                "confidence": opportunity["confidence"],
                "relevance": opportunity["relevance"],
                "impact": opportunity["impact"],
                "live_value": opportunity["live_value"],
                "serves_building_toward": opportunity.get("serves_building_toward", ""),
            }
        )
    return nodes


def _parse_edges(text: str) -> list[dict[str, str]]:
    edges: list[dict[str, str]] = []
    for line in bullet_lines(extract_section(text, "## Edges")):
        if is_none_marker(line):
            continue
        match = re.match(r"- `([^`]+)` -> `([^`]+)` \| relation=([^\n]+)", line)
        if not match:
            continue
        edges.append({"source": match.group(1).strip(), "target": match.group(2).strip(), "relation": match.group(3).strip()})
    return edges


def _parse_opportunities(text: str, tasks: list[Any]) -> list[dict[str, Any]]:
    opportunities_by_id: dict[str, dict[str, Any]] = {}
    for line in bullet_lines(extract_section(text, "## Active Opportunities")):
        if is_none_marker(line):
            continue
        data = _parse_pipe_line(line)
        opportunity_id = data.get("label", "")
        if not opportunity_id:
            continue
        raw_confidence = float(data.get("confidence", 0.0))
        live_confidence = resolve_confidence(raw_confidence)
        impact = float(data.get("impact", 0.0))
        live_value = opportunity_value(
            expected_value=float(data.get("expected_value", 0.0)),
            confidence=live_confidence,
            relevance=float(data.get("relevance", 0.0)),
            impact=impact,
            weights=SCORING_WEIGHTS,
        )
        opportunities_by_id[opportunity_id] = {
            "id": opportunity_id,
            "status": data.get("status", "active"),
            "relevance": float(data.get("relevance", 0.0)),
            "impact": impact,
            "expected_value": float(data.get("expected_value", 0.0)),
            "confidence": live_confidence,
            "live_value": live_value,
            "serves_building_toward": data.get("serves_building_toward", ""),
        }
    return list(opportunities_by_id.values())


def _parse_snapshot(text: str) -> dict[str, Any]:
    body = extract_section(text, "## Iteration Snapshot")
    return {
        "iteration": int(_float_after("Iteration", body, 0.0)),
        "graph_delta_summary": _text_after("Graph delta summary", body),
        "new_nodes": int(_float_after("New nodes", body, 0.0)),
        "new_edges": int(_float_after("New edges", body, 0.0)),
    }


def _parse_promoted(text: str) -> list[dict[str, str]]:
    promoted: list[dict[str, str]] = []
    for line in bullet_lines(extract_section(text, "## Promoted Opportunities")):
        if is_none_marker(line):
            continue
        match = re.match(r"- `([^`]+)` \| promoted_to=`([^`]+)` \| reason=(.*)", line)
        if not match:
            continue
        promoted.append({"id": match.group(1).strip(), "story_id": match.group(2).strip(), "reason": match.group(3).strip()})
    return promoted


def _parse_environment(project_dir: Path) -> dict[str, Any]:
    text = read_file(project_dir / ".ralph" / "environment.md")

    def _vars(heading: str) -> list[dict[str, str]]:
        values: list[dict[str, str]] = []
        for line in bullet_lines(extract_section(text, heading)):
            if is_none_marker(line):
                continue
            data = _parse_pipe_line(line)
            values.append(
                {
                    "name": data.get("label", ""),
                    "status": data.get("status", ""),
                    "source": data.get("source", ""),
                    "required_by": data.get("required_by", ""),
                    "notes": data.get("notes", ""),
                }
            )
        return values

    sources = extract_section(text, "## Sources")
    return {
        "loaded_env_files": _text_after("Loaded env files", sources),
        "inventory_generated_from": _text_after("Inventory generated from", sources),
        "generated_at": _text_after("Generated at", sources),
        "available": _vars("## Available Variables"),
        "required": _vars("## Inferred Required Variables"),
        "missing": _vars("## Missing Variables"),
        "notes": [line[2:].strip() for line in bullet_lines(extract_section(text, "## Notes"))],
    }


def _parse_requirements(project_dir: Path) -> dict[str, Any]:
    text = read_file(project_dir / ".ralph" / "requirements.md")
    sources = extract_section(text, "## Sources")
    scanned_raw = _text_after("PRD or spec files scanned", sources)
    scanned_files = [
        item.strip()
        for item in scanned_raw.split(",")
        if item.strip() and item.strip() != "(none found)"
    ]

    primary_prd_file = ""
    for path in scanned_files:
        if Path(path).name in {"PRD.md", "prd.md"}:
            primary_prd_file = path
            break
    if not primary_prd_file and scanned_files:
        primary_prd_file = scanned_files[0]

    def _summary_items(heading: str) -> list[dict[str, str]]:
        items: list[dict[str, str]] = []
        for line in bullet_lines(extract_section(text, heading)):
            if is_none_marker(line):
                continue
            source_match = re.search(r"\|\s*source=([^\n]+)$", line)
            item_text = re.sub(r"\s*\|\s*source=[^\n]+$", "", line[2:].strip()).strip()
            items.append({"text": item_text, "source": source_match.group(1).strip() if source_match else ""})
        return items

    functional_requirements: list[dict[str, str]] = []
    for line in bullet_lines(extract_section(text, "## Functional Requirements")):
        if is_none_marker(line):
            continue
        requirement_id_match = re.search(r"`(FR-[^`]+)`", line)
        title_match = re.search(r"title=([^|]+)", line)
        summary_match = re.search(r"summary=([^|]+)", line)
        source_match = re.search(r"source=([^\n]+)$", line)
        functional_requirements.append(
            {
                "id": requirement_id_match.group(1).strip() if requirement_id_match else "",
                "title": title_match.group(1).strip() if title_match else "",
                "summary": summary_match.group(1).strip() if summary_match else "",
                "source": source_match.group(1).strip() if source_match else "",
            }
        )

    return {
        "scanned_files": scanned_files,
        "primary_prd_file": primary_prd_file,
        "extraction_rule": _text_after("Extraction rule", sources),
        "product_summary": _summary_items("## Product Summary"),
        "product_goals": _summary_items("## Product Goals"),
        "non_goals": _summary_items("## Non-Goals"),
        "product_principles": _summary_items("## Product Principles"),
        "ux_notes": _summary_items("## UX and Interface Notes"),
        "information_architecture": _summary_items("## Information Architecture"),
        "non_functional_requirements": _summary_items("## Non-Functional Requirements"),
        "ai_system_notes": _summary_items("## AI System Notes"),
        "functional_requirements": functional_requirements,
    }


def _parse_plan(project_dir: Path) -> dict[str, Any]:
    text = read_file(project_dir / ".ralph" / "plan.md")
    tasks, pending_tasks = parse_plan(project_dir)
    notes = extract_section(text, "## Reprioritization Notes")
    return {
        "tasks": [asdict(task) for task in tasks],
        "pending_task_count": len(pending_tasks),
        "reprioritization": {
            "last_iteration": int(_float_after("Last reprioritized iteration", notes, 0.0)),
            "reason": _text_after("Why the current top tasks are on top", notes),
        },
    }


def _parse_current_task(project_dir: Path) -> dict[str, str]:
    text = read_file(project_dir / ".ralph" / "current-task.md")
    detail = extract_section(text, "## Task Detail")
    return {
        "kind": _text_after("Kind", detail),
        "skill": _text_after("Skill", detail),
        "skill_file": _text_after("Skill file", detail),
    }


def _parse_run_state(project_dir: Path) -> dict[str, Any]:
    text = read_file(project_dir / ".ralph" / "run-state.md")
    current = extract_section(text, "## Current")
    metrics = extract_section(text, "## Metrics")
    decisions = extract_section(text, "## Decisions")
    completion = extract_section(text, "## Completion")
    delta = extract_section(text, "## Iteration Delta")
    parsed = parse_run_state(project_dir)
    return {
        "current": {
            "iteration": parsed.iteration,
            "selected_story": parsed.selected_story,
            "track": parsed.selected_track,
            "reason": parsed.reason,
        },
        "metrics": {
            "contract_utility": _float_after("Contract utility", metrics),
            "opportunity_pressure": _float_after("Opportunity pressure", metrics),
            "remaining_graph_value": _float_after("Remaining graph value", metrics),
            "divergence_threshold": _float_after("Divergence threshold", metrics),
        },
        "decisions": {
            "top_opportunity": _normalize_reference_value(_text_after("Top opportunity", decisions), ("opp", "graph")),
            "next_task": _normalize_reference_value(_text_after("Next task", decisions), ("story", "explore")),
            "next_task_track": _text_after("Next task track", decisions),
        },
        "verification": parsed.verification,
        "completion": {
            "stable_loops": int(_float_after("Stable loops", completion, 0.0)),
            "baseline_floor_satisfied": _text_after("Baseline floor satisfied", completion).lower() == "true",
            "original_spec_complete": _text_after("Original spec complete", completion).lower() == "true",
            "done": _text_after("Done", completion).lower() == "true",
        },
        "delta": {
            "new_graph_nodes": int(_float_after("New graph nodes", delta, 0.0)),
            "new_graph_edges": int(_float_after("New graph edges", delta, 0.0)),
            "graph_delta": _float_after("Graph delta", delta, 0.0),
        },
    }


def _parse_intent_summary(project_dir: Path) -> dict[str, Any]:
    text = read_file(project_dir / ".ralph" / "intent.md")
    summary = extract_section(text, "## Summary")
    source_inputs = extract_section(text, "## Source Inputs")
    floor = extract_section(text, "## Original Spec Floor")
    building_toward_section = extract_section(text, "## Building Toward")
    building_toward = ""
    for _bt_line in building_toward_section.strip().split("\n"):
        _bt_cleaned = _bt_line.strip().strip("- ").strip()
        if _bt_cleaned and not _bt_cleaned.startswith("#"):
            building_toward = _bt_cleaned
            break
    contract, budget, thresholds, extras = parse_intent(project_dir)
    return {
        "project": _text_after("Project", summary, project_dir.name),
        "user_outcome": _text_after("User outcome", summary),
        "building_toward": building_toward,
        "source_inputs": {
            "prd_or_spec_files": _text_after("PRD or spec files", source_inputs),
            "repository_signals": _text_after("Repository signals", source_inputs),
            "missing_context": _text_after("Missing context", source_inputs),
        },
        "floor": {
            "non_negotiable_outcomes": _text_after("Non-negotiable outcomes", floor),
            "explicit_scope_floor": _text_after("Explicit scope floor", floor),
        },
        "anti_goals": list(contract.anti_goals),
        "budget": {"commitment": budget.commitment, "exploration": budget.exploration},
        "thresholds": {
            "contract": thresholds.contract,
            "divergence_base": thresholds.divergence_base,
            "divergence_alignment_factor": thresholds.divergence_alignment_factor,
            "stable_iterations_required": int(extras["stable_iterations_required"]),
            "remaining_graph_value_threshold": extras["remaining_graph_value_threshold"],
            "graph_max_nodes": int(extras["graph_max_nodes"]),
            "graph_max_edges": int(extras["graph_max_edges"]),
            "active_opportunity_cap": int(extras["active_opportunity_cap"]),
            "story_max_size": int(extras["story_max_size"]),
        },
    }


def _parse_graph(project_dir: Path) -> dict[str, Any]:
    text = read_file(project_dir / ".ralph" / "graph.md")
    tasks, _ = parse_plan(project_dir)
    opportunities = sorted(_parse_opportunities(text, tasks), key=lambda item: item["live_value"], reverse=True)
    nodes = _parse_graph_nodes(text, opportunities)
    frontier_pressure = opportunities[0]["live_value"] if opportunities else 0.0
    remaining_graph_value = sum(item["live_value"] for item in opportunities)
    return {
        "snapshot": _parse_snapshot(text),
        "nodes": nodes,
        "edges": _parse_edges(text),
        "opportunities": opportunities,
        "promoted": _parse_promoted(text),
        "stats": {
            "node_count": len({node["id"] for node in nodes if node.get("id")}),
            "edge_count": len(_parse_edges(text)),
            "active_opportunity_count": len(opportunities),
            "frontier_pressure": frontier_pressure,
            "remaining_graph_value": remaining_graph_value,
            "top_opportunity": opportunities[0]["id"] if opportunities else "",
        },
    }


def _recent_lines(path: Path, limit: int = 10) -> list[str]:
    text = read_file(path)
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    return lines[-limit:]


def _parse_loop_history(project_dir: Path) -> dict[str, Any]:
    local_timezone = datetime.now().astimezone().tzinfo

    def _parse_timestamp(value: str) -> datetime:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=local_timezone)
        return parsed

    loops: dict[int, dict[str, Any]] = {}
    for line in read_file(progress_path(project_dir)).splitlines():
        match = re.match(r"(?P<timestamp>\S+)\s+(?P<event>loop_(?:start|stage|end))\s*(?P<rest>.*)", line)
        if not match:
            continue
        event = match.group("event")
        timestamp = match.group("timestamp")
        fields = {
            field_match.group(1): field_match.group(2)
            for field_match in re.finditer(r"([a-z_]+)=([^ ]+)", match.group("rest"))
        }
        iteration = int(fields.get("iteration", "0") or 0)
        if iteration <= 0:
            continue
        loop = loops.setdefault(
            iteration,
            {
                "iteration": iteration,
                "pass_index": 0,
                "total_passes": 0,
                "started_at": "",
                "ended_at": "",
                "duration_seconds": 0.0,
                "result": "",
                "story": "",
                "updates": [],
            },
        )
        if event == "loop_start":
            loop["started_at"] = timestamp
            loop["pass_index"] = int(fields.get("pass", "0") or 0)
            loop["total_passes"] = int(fields.get("total_passes", "0") or 0)
        elif event == "loop_stage":
            loop["updates"].append(
                {
                    "timestamp": timestamp,
                    "phase": fields.get("phase", ""),
                    "status": fields.get("status", ""),
                    "note": fields.get("note", "").replace("_", " "),
                    "duration_seconds": float(fields.get("duration_seconds", "0.0") or 0.0),
                }
            )
        elif event == "loop_end":
            loop["ended_at"] = timestamp
            loop["pass_index"] = int(fields.get("pass", loop["pass_index"]) or 0)
            loop["total_passes"] = int(fields.get("total_passes", loop["total_passes"]) or 0)
            loop["duration_seconds"] = float(fields.get("duration_seconds", "0.0") or 0.0)
            loop["result"] = fields.get("result", "").replace("_", " ")
            loop["story"] = fields.get("story", "")

    ordered = sorted(loops.values(), key=lambda item: item["iteration"], reverse=True)
    current = ordered[0] if ordered else None
    if current and current.get("started_at") and not current.get("ended_at"):
        try:
            current["duration_seconds"] = max(
                0.0,
                (datetime.now().astimezone() - _parse_timestamp(current["started_at"])).total_seconds(),
            )
        except ValueError:
            current["duration_seconds"] = 0.0
    return {"current": current, "recent": ordered[:6]}


def _differs(left: float, right: float, tolerance: float = 0.01) -> bool:
    return abs(left - right) > tolerance


def build_dashboard_state(project_dir: Path) -> dict[str, Any]:
    issues = validate_project(project_dir)
    evaluation = asdict(evaluate_project(project_dir))
    intent = _parse_intent_summary(project_dir)
    graph = _parse_graph(project_dir)
    plan = _parse_plan(project_dir)
    current_task = _parse_current_task(project_dir)
    run_state = _parse_run_state(project_dir)
    environment = _parse_environment(project_dir)
    requirements = _parse_requirements(project_dir)
    loop_history = _parse_loop_history(project_dir)

    live_iteration = max(
        int(run_state["current"]["iteration"]),
        int(graph["snapshot"]["iteration"]),
        int(plan["reprioritization"]["last_iteration"]),
    )

    state_warnings: list[str] = []
    if run_state["current"]["iteration"] != graph["snapshot"]["iteration"]:
        state_warnings.append("Run-state iteration and graph iteration differ. The dashboard is showing the highest live iteration across Ralph state files.")
    if run_state["metrics"]["contract_utility"] and _differs(run_state["metrics"]["contract_utility"], evaluation["contract_utility"], tolerance=0.15):
        state_warnings.append("Run-state contract utility differs from the live evaluator. Ralph likely updated run-state before refreshing intent criterion scores.")
    if _differs(run_state["metrics"]["opportunity_pressure"], evaluation["opportunity_pressure"]):
        state_warnings.append("Run-state opportunity pressure differs from the live evaluator. The dashboard is using the live evaluator value.")
    if _differs(run_state["metrics"]["remaining_graph_value"], evaluation["remaining_graph_value"]):
        state_warnings.append("Run-state remaining graph value differs from the live evaluator. The dashboard is using the live evaluator value.")
    if _differs(run_state["metrics"]["divergence_threshold"], evaluation["divergence_threshold"]):
        state_warnings.append("Run-state divergence threshold differs from the live evaluator. The dashboard is using the live evaluator value.")
    if run_state["completion"]["stable_loops"] != evaluation["stable_loops"]:
        state_warnings.append("Run-state stable loops differs from the live evaluator. Stable loops are derived from live quiet-state plus progress history.")
    if run_state["completion"]["baseline_floor_satisfied"] != evaluation["baseline_floor_satisfied"]:
        state_warnings.append("Run-state baseline-floor status differs from the live evaluator. The dashboard is using the live evaluator status.")
    if run_state["completion"]["original_spec_complete"] != evaluation["original_spec_complete"]:
        state_warnings.append("Run-state original-spec-complete status differs from the live evaluator. The dashboard is using the live evaluator status.")
    if run_state["completion"]["done"] != evaluation["done"]:
        state_warnings.append("Run-state done status differs from the live evaluator. The dashboard is using the live evaluator status.")
    if run_state["decisions"]["top_opportunity"] and run_state["decisions"]["top_opportunity"] != evaluation["top_opportunity_id"]:
        state_warnings.append("Run-state top opportunity differs from the live evaluator. The dashboard is showing the live evaluator’s top opportunity.")
    if evaluation["discovery_debt_pressure"] > 0:
        state_warnings.append(
            "Live opportunity pressure includes discovery debt because the graph frontier is still under-specified. Graph-only opportunity values may be lower than the live evaluator value."
        )
    if requirements["primary_prd_file"] and intent["source_inputs"]["prd_or_spec_files"]:
        if requirements["primary_prd_file"] not in intent["source_inputs"]["prd_or_spec_files"]:
            state_warnings.append(
                "Intent source inputs differ from the primary PRD discovered in requirements.md. The dashboard is showing the requirements-derived PRD source."
            )

    functional_requirement_ids = [item["id"] for item in requirements["functional_requirements"] if item["id"]]
    covered_functional_requirement_ids: set[str] = set()
    for task in plan["tasks"]:
        if task["track"] != "commitment":
            continue
        covered_functional_requirement_ids.update(re.findall(r"FR-[A-Za-z0-9_-]+", task.get("source", "")))

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "project": {
            "path": str(project_dir.resolve()),
            "name": intent["project"],
            "user_outcome": intent["user_outcome"],
        },
        "building_toward": intent.get("building_toward", ""),
        "intent": intent,
        "plan": plan,
        "current_task": current_task,
        "graph": graph,
        "environment": environment,
        "requirements": {
            **requirements,
            "functional_requirement_count": len(functional_requirement_ids),
            "covered_functional_requirement_count": len(set(functional_requirement_ids) & covered_functional_requirement_ids),
            "uncovered_functional_requirement_ids": [
                requirement_id for requirement_id in functional_requirement_ids if requirement_id not in covered_functional_requirement_ids
            ],
        },
        "run_state": run_state,
        "evaluator": evaluation,
        "live_status": {
            "iteration": live_iteration,
            "contract_utility": evaluation["contract_utility"],
            "contract_threshold": intent["thresholds"]["contract"],
            "divergence_threshold": evaluation["divergence_threshold"],
            "opportunity_pressure": evaluation["opportunity_pressure"],
            "real_opportunity_pressure": evaluation["real_opportunity_pressure"],
            "discovery_debt_pressure": evaluation["discovery_debt_pressure"],
            "opportunity_pressure_source": evaluation["opportunity_pressure_source"],
            "remaining_graph_value": evaluation["remaining_graph_value"],
            "remaining_graph_value_threshold": intent["thresholds"]["remaining_graph_value_threshold"],
            "top_opportunity": evaluation["top_opportunity_id"],
            "top_opportunity_value": evaluation["top_opportunity_value"],
            "top_opportunity_confidence": evaluation["top_opportunity_confidence"],
            "next_task": evaluation["next_task_id"],
            "next_task_track": evaluation["next_task_track"],
            "graph_delta": evaluation["graph_delta"],
            "baseline_floor_satisfied": evaluation["baseline_floor_satisfied"],
            "original_spec_complete": evaluation["original_spec_complete"],
            "stable_loops": evaluation["stable_loops"],
            "stable_loops_required": evaluation["stable_loops_required"],
            "done": evaluation["done"],
            "done_checks": [
                {
                    "label": "Contract utility meets threshold",
                    "passed": evaluation["contract_utility"] >= intent["thresholds"]["contract"],
                    "detail": f"{evaluation['contract_utility']:.3f} / {intent['thresholds']['contract']:.3f}",
                },
                {
                    "label": "Commitment tasks complete",
                    "passed": evaluation["original_spec_complete"],
                    "detail": "all commitment stories done" if evaluation["original_spec_complete"] else "commitment stories remain",
                },
                {
                    "label": "Opportunity pressure is below divergence threshold",
                    "passed": evaluation["opportunity_pressure"] <= evaluation["divergence_threshold"],
                    "detail": f"{evaluation['opportunity_pressure']:.3f} / {evaluation['divergence_threshold']:.3f}",
                },
                {
                    "label": "Remaining graph value is below residual threshold",
                    "passed": evaluation["remaining_graph_value"] <= intent["thresholds"]["remaining_graph_value_threshold"],
                    "detail": f"{evaluation['remaining_graph_value']:.3f} / {intent['thresholds']['remaining_graph_value_threshold']:.3f}",
                },
                {
                    "label": "Stable loops requirement is met",
                    "passed": evaluation["stable_loops"] >= evaluation["stable_loops_required"],
                    "detail": f"{evaluation['stable_loops']} / {evaluation['stable_loops_required']}",
                },
            ],
        },
        "consistency": {
            "graph_frontier_pressure": graph["stats"]["frontier_pressure"],
            "graph_remaining_graph_value": graph["stats"]["remaining_graph_value"],
            "graph_top_opportunity": graph["stats"]["top_opportunity"],
        },
        "validation_issues": [{"path": str(issue.path), "message": issue.message} for issue in issues],
        "state_warnings": state_warnings,
        "progress": {"recent_lines": _recent_lines(project_dir / "progress.txt")},
        "loop_history": loop_history,
        "snapshot_index": list_snapshots(project_dir),
    }


def _asset_response(path: Path) -> tuple[bytes, str]:
    content = path.read_bytes()
    content_type = {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
    }.get(path.suffix, "application/octet-stream")
    return content, content_type


def _make_handler(project_dir: Path) -> type[BaseHTTPRequestHandler]:
    class DashboardHandler(BaseHTTPRequestHandler):
        def _send(self, body: bytes, content_type: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in {"", "/", "/index.html"}:
                body, content_type = _asset_response(ASSET_DIR / "index.html")
                self._send(body, content_type)
                return
            if parsed.path == "/app.js":
                body, content_type = _asset_response(ASSET_DIR / "app.js")
                self._send(body, content_type)
                return
            if parsed.path == "/styles.css":
                body, content_type = _asset_response(ASSET_DIR / "styles.css")
                self._send(body, content_type)
                return
            if parsed.path == "/api/state":
                state = build_dashboard_state(project_dir)
                self._send(json.dumps(state).encode("utf-8"), "application/json; charset=utf-8")
                return
            if parsed.path.startswith("/api/snapshot/"):
                try:
                    iteration = int(parsed.path.split("/")[-1])
                except ValueError:
                    self._send(b"Invalid iteration", "text/plain; charset=utf-8", status=400)
                    return
                snap = load_snapshot(project_dir, iteration)
                if snap is None:
                    self._send(b"Snapshot not found", "text/plain; charset=utf-8", status=404)
                    return
                self._send(json.dumps(snap).encode("utf-8"), "application/json; charset=utf-8")
                return
            self._send(b"Not Found", "text/plain; charset=utf-8", status=404)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
            return

    return DashboardHandler


def _bind_dashboard_server(host: str, port: int, handler: type[BaseHTTPRequestHandler], max_attempts: int = 20) -> tuple[ThreadingHTTPServer, int]:
    last_error: OSError | None = None
    for offset in range(max_attempts):
        candidate_port = port + offset
        try:
            return ThreadingHTTPServer((host, candidate_port), handler), candidate_port
        except OSError as exc:
            last_error = exc
            if exc.errno not in {48, 98}:
                raise
    if last_error is not None:
        raise last_error
    raise OSError("Unable to bind Ralph dashboard server")


def serve_dashboard(project_dir: Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    ralph_dir = project_dir / ".ralph"
    if not ralph_dir.exists():
        raise SystemExit(f"Missing Ralph state directory: {ralph_dir}")

    handler = _make_handler(project_dir.resolve())
    server, bound_port = _bind_dashboard_server(host, port, handler)
    address = f"http://{host}:{bound_port}"
    if bound_port != port:
        print(f"Port {port} was in use, using {bound_port} instead.")
    print(f"Ralph dashboard serving {project_dir.resolve()} at {address}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nRalph dashboard stopped.")
    finally:
        server.server_close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the Ralph monitoring dashboard")
    parser.add_argument("project_dir", nargs="?", default=".")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    serve_dashboard(Path(args.project_dir).resolve(), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
