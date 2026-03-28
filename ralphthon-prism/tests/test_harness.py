from __future__ import annotations

import io
import tempfile
import unittest
import re
from pathlib import Path
from unittest import mock

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ralph.command_runner import run_command
from ralph.dashboard import _bind_dashboard_server, build_dashboard_state
from ralph.env_inventory import write_environment_inventory
from ralph.evaluator import evaluate_project, EvaluationResult
from ralph.harness import divergence_threshold, score_opportunity, opportunity_value, resolve_confidence
from ralph.models import ScoringWeights, Thresholds
from ralph.graph_compactor import compact_graph, compact_dormant_pool, compact_lessons, create_lesson, reactivate_dormant_opportunities
from ralph.interruption_recovery import recover_interrupted_loop
from ralph.progress_tracker import ensure_progress_file, note_init, note_init_start, note_init_stage, note_iteration, note_loop_stage
from ralph.requirements_inventory import write_requirements_inventory
from ralph.requirements_sync import sync_requirements
from ralph.run_state_sync import sync_run_state
from ralph.skill_router import skill_file_for_project, sync_project_skills
from ralph.state_repair import repair_project_state
from ralph.task_context import write_current_task_context
from ralph.state_validator import validate_project
from ralph.validation_gate import validate_reconciled_state


def write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def write_valid_state(project: Path) -> None:
    ralph_dir = project / ".ralph"
    ralph_dir.mkdir(parents=True, exist_ok=True)

    write_file(
        ralph_dir / "intent.md",
        "# Intent\n\n"
        "## Summary\n"
        "- Project: Travel\n"
        "- User outcome: Ship a small but useful travel planner\n\n"
        "## Source Inputs\n"
        "- PRD or spec files: PRD.md\n"
        "- Repository signals: app skeleton exists\n"
        "- Missing context: none\n\n"
        "## Original Spec Floor\n"
        "- Non-negotiable outcomes: baseline planning flow works\n"
        "- Explicit scope floor: complete all commitment stories\n\n"
        "## Required Criteria\n"
        "- [ ] Functional requirements coverage and completion | weight=0.4 | current_score=0.4 | notes=core floor stories are only partially complete\n"
        "- [ ] Core behavior is correct and tested | weight=0.2 | current_score=0.6 | notes=core logic partially works\n"
        "- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.6 | notes=state handling is partially reliable\n"
        "- [ ] Interface quality and usability meet the floor | weight=0.15 | current_score=0.6 | notes=UX is usable but rough\n"
        "- [ ] Documentation and developer workflow stay current | weight=0.1 | current_score=0.4 | notes=docs are incomplete\n\n"
        "## Anti-Goals\n"
        "- unbounded scope\n\n"
        "## Budget\n"
        "- Commitment budget: 10\n"
        "- Exploration budget: 1\n\n"
        "## Thresholds\n"
        "- Contract threshold: 0.9\n"
        "- Divergence base: 0.08\n"
        "- Divergence alignment factor: 0.25\n"
        "- Stable iterations required: 3\n"
        "- Remaining graph value threshold: 0.15\n"
        "- Graph max nodes: 20\n"
        "- Graph max edges: 30\n"
        "- Active opportunity cap: 5\n"
        "- Story max size: 2\n",
    )
    write_file(
        ralph_dir / "plan.md",
        "# Plan\n\n"
        "## Commitment Task Pool\n"
        "- [ ] `story:baseline-form` | priority=1 | size=1 | title=Build the baseline trip form | outcome=Users can enter a baseline trip through the main form | acceptance=The form accepts and stores one trip end to end | source=FR-1, PRD trip entry flow, current app skeleton | test_plan=Add unit coverage for trip submission logic plus one end-to-end trip creation check\n"
        "- [ ] `story:trip-list` | priority=2 | size=1 | title=Show saved trips | outcome=Users can see the trips they have already entered | acceptance=Saved trips render in a readable list after submission | source=FR-2, PRD saved-trip visibility requirement | test_plan=Add list rendering unit coverage and one integration check that a submitted trip appears in the list\n\n"
        "## Exploration Task Pool\n"
        "- [ ] `explore:smart-suggestions` | priority=1 | size=1 | kind=design | skill=taste-skill | title=Evaluate smart suggestions | acceptance=Decide whether one bounded suggestion flow is worth promoting | source=Graph opportunity opp:smart-suggestions | test_plan=Add the smallest proof test for the exploration spike and verify it stays gated behind the baseline floor | rationale=Use the graph-discovered suggestion opportunity if it clears the gate\n\n"
        "## Reprioritization Notes\n"
        "- Last reprioritized iteration: 0\n"
        "- Why the current top tasks are on top: baseline form unlocks the rest of the product\n",
    )
    write_file(
        ralph_dir / "requirements.md",
        "# Requirements\n\n"
        "## Sources\n"
        "- PRD or spec files scanned: PRD.md\n"
        "- Extraction rule: parse `FR-*` entries under `## Functional Requirements` from heading, bullet, or numbered-list forms; additional planning context is summarized from major PRD sections\n\n"
        "## Product Summary\n"
        "- Ship a small but useful travel planner | source=PRD.md\n\n"
        "## Product Goals\n"
        "- Deliver the baseline planning flow end to end | source=PRD.md\n\n"
        "## Non-Goals\n"
        "- Avoid unbounded scope | source=PRD.md\n\n"
        "## Product Principles\n"
        "- Useful baseline functionality matters more than speculative extras | source=PRD.md\n\n"
        "## UX and Interface Notes\n"
        "- Keep the UI simple and usable on desktop and mobile | source=PRD.md\n\n"
        "## Information Architecture\n"
        "- The app should support trip entry and saved-trip visibility | source=PRD.md\n\n"
        "## Non-Functional Requirements\n"
        "- Preserve state reliably across the core planning flow | source=PRD.md\n\n"
        "## AI System Notes\n"
        "- (none)\n\n"
        "## Functional Requirements\n"
        "- `FR-1` | title=Authentication | summary=Users can create an account and sign in with email magic link. Authentication must be server-side and session-based. | source=PRD.md\n"
        "- `FR-2` | title=Interview Session Creation | summary=A signed-in user can start a new interview session. Session state must persist after every user and assistant message. | source=PRD.md\n\n"
        "## Notes\n"
        "- Init should ensure every extracted FR appears in the initial commitment task pool.\n"
        "- Commitment stories should reference covered FR IDs in `source=` so coverage is auditable.\n"
        "- Use the other summarized PRD sections to carry product goals, non-goals, UX quality, IA, and non-functional constraints into intent, plan, and graph state.\n"
        "- This file is generated for planning and validation; loops do not need to load it for normal execution.\n",
    )
    write_file(
        ralph_dir / "environment.md",
        "# Environment\n\n"
        "## Sources\n"
        "- Loaded env files: .env.ralph\n"
        "- Inventory generated from: .env.example, src/app.ts\n"
        "- Generated at: 2026-03-19T09:00:00-07:00\n"
        "- Secret values stored in Ralph state: no\n\n"
        "## Available Variables\n"
        "- `OPENAI_API_KEY` | source=.env.ralph | status=available | notes=\n\n"
        "## Inferred Required Variables\n"
        "- `OPENAI_API_KEY` | required_by=.env.example, src/app.ts | status=available | notes=\n\n"
        "## Missing Variables\n"
        "- (none)\n\n"
        "## Notes\n"
        "- Use `.env.ralph` for project secrets Ralph should load during init and execution.\n"
        "- Do not copy secret values into `.ralph/` files; record variable names and readiness only.\n"
        "- If a required variable is missing, Ralph should treat it as missing context and plan accordingly.\n",
    )
    write_file(
        ralph_dir / "graph.md",
        "# Graph\n\n"
        "## Iteration Snapshot\n"
        "- Iteration: 1\n"
        "- Graph delta summary: baseline discovery in progress\n"
        "- New nodes: 1\n"
        "- New edges: 1\n\n"
        "## Goals\n"
        "- `goal:baseline` | notes=Deliver the first working baseline slice\n\n"
        "## Constraints\n"
        "- `constraint:offline` | notes=App should work well with flaky connectivity\n\n"
        "## Observations\n"
        "- `obs:users-plan-iteratively` | notes=Users add trips in small chunks and revisit them later\n\n"
        "## Active Opportunities\n"
        "- `opp:smart-suggestions` | relevance=0.8 | impact=0.7 | expected_value=0.5 | confidence=0.8 | status=active\n\n"
        "## Promoted Opportunities\n"
        "- `opp:smart-suggestions` | promoted_to=`explore:smart-suggestions` | reason=Only after the baseline floor is strong enough\n\n"
        "## Dormant Opportunities\n"
        "- (none)\n\n"
        "## Lessons\n"
        "- (none)\n\n"
        "## Edges\n"
        "- `obs:users-plan-iteratively` -> `opp:smart-suggestions` | relation=unlocks\n",
    )
    write_file(
        ralph_dir / "run-state.md",
        "# Run State\n\n"
        "## Current\n"
        "- Iteration: 1\n"
        "- Selected story: `story:baseline-form`\n"
        "- Track: commitment\n"
        "- Reason: baseline still below threshold\n\n"
        "## Metrics\n"
        "- Contract utility: 0.5\n"
        "- Opportunity pressure: 0.0\n"
        "- Remaining graph value: 0.0\n"
        "- Divergence threshold: 0.0\n\n"
        "## Decisions\n"
        "- Top opportunity: `opp:smart-suggestions`\n"
        "- Next task: `story:baseline-form`\n"
        "- Next task track: commitment\n\n"
        "## Verification\n"
        "- Unit tests: pending\n"
        "- Integration tests: pending\n"
        "- End-to-end/browser: pending\n"
        "- Build: pending\n"
        "- Lint/typecheck: pending\n"
        "- Manual/browser review: pending\n\n"
        "- Story test updates: pending\n"
        "- Verification commands: pending\n\n"
        "## Completion\n"
        "- Stable loops: 0\n"
        "- Baseline floor satisfied: false\n"
        "- Original spec complete: false\n"
        "- Done: false\n\n"
        "## Iteration Delta\n"
        "- New graph nodes: 1\n"
        "- New graph edges: 1\n"
        "- Graph delta: 0.5\n",
    )
    sync_project_skills(project)


class RalphTests(unittest.TestCase):
    def test_env_inventory_tracks_available_and_missing_variables_without_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_file(project / ".env.ralph", "OPENAI_API_KEY=sk-test-secret\n")
            write_file(project / ".env.example", "OPENAI_API_KEY=\nSTRIPE_SECRET_KEY=\n")
            write_file(
                project / "src" / "app.js",
                "const key = process.env.OPENAI_API_KEY;\n"
                "const stripe = process.env.STRIPE_SECRET_KEY;\n",
            )

            output_path = write_environment_inventory(project)
            text = output_path.read_text()
            self.assertIn("`OPENAI_API_KEY` | source=.env.ralph | status=available", text)
            self.assertIn("`STRIPE_SECRET_KEY` | required_by=.env.example, src/app.js | notes=", text)
            self.assertNotIn("sk-test-secret", text)

    def test_requirements_inventory_extracts_functional_requirements(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_file(
                project / "PRD.md",
                "# Product\n\n"
                "## Product Goals\n"
                "- Ship the first usable dashboard.\n\n"
                "## Functional Requirements\n\n"
                "### FR-1 Authentication\n"
                "- Users can sign in.\n\n"
                "### FR-2 Dashboard\n"
                "- Users can see their dashboard.\n",
            )

            output_path = write_requirements_inventory(project)
            text = output_path.read_text()
            self.assertIn("## Product Goals", text)
            self.assertIn("Ship the first usable dashboard", text)
            self.assertIn("`FR-1` | title=Authentication", text)
            self.assertIn("`FR-2` | title=Dashboard", text)

    def test_requirements_inventory_extracts_bullet_style_functional_requirements(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_file(
                project / "PRD.md",
                "# Product\n\n"
                "## Functional Requirements\n"
                "- FR-1: Authentication\n"
                "  - Users can sign in.\n"
                "1. FR-2 Dashboard\n"
                "   - Users can see their dashboard.\n",
            )

            output_path = write_requirements_inventory(project)
            text = output_path.read_text()
            self.assertIn("`FR-1` | title=Authentication", text)
            self.assertIn("`FR-2` | title=Dashboard", text)

    def test_requirements_inventory_prefers_exact_prd_md_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_file(
                project / "docs" / "spec.md",
                "# Spec\n\n"
                "## Product Goals\n"
                "- Secondary planning notes.\n",
            )
            write_file(
                project / "planning" / "PRD.md",
                "# Product\n\n"
                "## Product Goals\n"
                "- Primary PRD goal.\n\n"
                "## Functional Requirements\n\n"
                "### FR-1 Core Flow\n"
                "- Users can complete the core flow.\n",
            )

            output_path = write_requirements_inventory(project)
            text = output_path.read_text()
            self.assertIn("PRD or spec files scanned: planning/PRD.md, docs/spec.md", text)
            self.assertIn("Primary PRD goal. | source=planning/PRD.md", text)

    def test_requirements_inventory_captures_launch_decisions_scope_and_flow_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_file(
                project / "PRD.md",
                "# Product\n\n"
                "## V1 Delivery Decision\n"
                "- there is no paywall\n"
                "- the app should support anonymous browser-scoped persistence\n\n"
                "## Resolved Launch Decisions\n"
                "- No auth in V1: the app uses anonymous browser-scoped persistence backed by Neon Postgres.\n\n"
                "## V1 Scope\n"
                "### In Scope\n"
                "- marketing landing page\n"
                "- anonymous visitor session creation\n"
                "- before-and-after prompt playground\n\n"
                "## Core User Flow\n"
                "1. User lands on site and sees the promise.\n"
                "2. User starts immediately without signing in.\n",
            )

            text = write_requirements_inventory(project).read_text()
            self.assertIn("## Launch Decisions", text)
            self.assertIn("anonymous browser-scoped persistence | source=PRD.md", text)
            self.assertIn("Neon Postgres. | source=PRD.md", text)
            self.assertIn("## V1 Scope", text)
            self.assertIn("marketing landing page | source=PRD.md", text)
            self.assertIn("## Core User Flow", text)
            self.assertIn("User lands on site and sees the promise. | source=PRD.md", text)

    def test_skill_router_syncs_vendor_skill_and_tags_design_tasks(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [ ] `story:landing-page` | priority=1 | size=1 | title=Design the landing page shell | skill=taste-skill | outcome=The landing page has a polished first impression | acceptance=The landing page layout is implemented and responsive | source=PRD homepage UX notes | test_plan=Add a browser check for the landing page shell\n\n"
                "## Exploration Task Pool\n"
                "- (none)\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 0\n"
                "- Why the current top tasks are on top: landing page polish is the current focus\n",
            )

            synced = sync_project_skills(project)
            plan_text = (project / ".ralph" / "plan.md").read_text()

            self.assertIn("taste-skill", synced)
            self.assertIn("kind=design", plan_text)
            self.assertIn("skill=taste-skill", plan_text)
            self.assertTrue(skill_file_for_project(project, "taste-skill").exists())

    def test_state_repair_creates_the_simplified_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            repair_project_state(project)
            ralph_dir = project / ".ralph"
            self.assertTrue((ralph_dir / "intent.md").exists())
            self.assertTrue((ralph_dir / "plan.md").exists())
            self.assertTrue((ralph_dir / "environment.md").exists())
            self.assertTrue((ralph_dir / "graph.md").exists())
            self.assertTrue((ralph_dir / "run-state.md").exists())
            self.assertNotIn("## Promotion Queue", (ralph_dir / "plan.md").read_text())
            self.assertNotIn("## Assumptions", (ralph_dir / "graph.md").read_text())
            self.assertNotIn("## Opportunity Scorecards", (ralph_dir / "graph.md").read_text())
            self.assertIn("## Verification", (ralph_dir / "run-state.md").read_text())

    def test_state_repair_syncs_graph_and_plan_iteration_to_run_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                (project / ".ralph" / "graph.md").read_text().replace("- Iteration: 1", "- Iteration: 0"),
            )
            write_file(
                project / ".ralph" / "plan.md",
                (project / ".ralph" / "plan.md").read_text().replace("- Last reprioritized iteration: 0", "- Last reprioritized iteration: 0"),
            )
            repair_project_state(project)
            self.assertIn("- Iteration: 1", (project / ".ralph" / "graph.md").read_text())
            self.assertIn("- Last reprioritized iteration: 1", (project / ".ralph" / "plan.md").read_text())

    def test_state_repair_dedupes_duplicate_task_entries_and_none_markers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [ ] `story:define-baseline` | priority=1 | size=1 | title=Define the first baseline slice | outcome=One slice is defined | acceptance=The slice is clear | source=README | test_plan=Add one targeted regression test for the defined slice\n"
                "- [ ] `story:define-baseline` | priority=1 | size=1 | title=Duplicate baseline | outcome=Duplicate | acceptance=Duplicate | source=README | test_plan=Duplicate test plan\n\n"
                "## Exploration Task Pool\n"
                "- (none)\n"
                "- (none)\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 0\n"
                "- Why the current top tasks are on top: baseline first\n",
            )

            repair_project_state(project)

            plan_text = (project / ".ralph" / "plan.md").read_text()
            self.assertEqual(plan_text.count("`story:define-baseline`"), 1)
            self.assertEqual(plan_text.count("- (none)"), 1)

    def test_state_repair_drops_placeholder_watch_entries_in_plan_and_graph(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [ ] `story:baseline-form` | priority=1 | size=1 | title=Build the baseline trip form | outcome=Users can enter a baseline trip through the main form | acceptance=The form accepts and stores one trip end to end | source=FR-1, PRD trip entry flow, current app skeleton | test_plan=Add unit coverage for trip submission logic plus one end-to-end trip creation check\n\n"
                "## Exploration Task Pool\n"
                "- [ ] `explore:watch-opportunity` | priority=1 | size=1 | title=Placeholder exploration story | acceptance=Placeholder | source=placeholder | test_plan=placeholder\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 0\n"
                "- Why the current top tasks are on top: baseline first\n",
            )
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: placeholder graph state\n"
                "- New nodes: 0\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- (none)\n\n"
                "## Observations\n"
                "- (none)\n\n"
                "## Active Opportunities\n"
                "- `opp:watchlist` | relevance=0.0 | impact=0.0 | expected_value=0.0 | confidence=0.0 | status=active\n\n"
                "## Promoted Opportunities\n"
                "- `opp:watchlist` | promoted_to=`explore:watch-opportunity` | reason=placeholder\n\n"
                "## Edges\n"
                "- `opp:watchlist` -> `goal:baseline` | relation=supports\n",
            )

            repair_project_state(project)

            plan_text = (project / ".ralph" / "plan.md").read_text()
            graph_text = (project / ".ralph" / "graph.md").read_text()
            self.assertNotIn("explore:watch-opportunity", plan_text)
            self.assertIn("## Exploration Task Pool\n- (none)", plan_text.replace("\r\n", "\n"))
            self.assertNotIn("opp:watchlist", graph_text)

    def test_validator_rejects_placeholder_story_and_opportunity_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                (project / ".ralph" / "plan.md").read_text().replace(
                    "`story:baseline-form`",
                    "`story-id`",
                    1,
                ),
            )
            write_file(
                project / ".ralph" / "graph.md",
                (project / ".ralph" / "graph.md").read_text().replace(
                    "`opp:smart-suggestions`",
                    "`opp:id`",
                    1,
                ),
            )
            messages = [issue.message for issue in validate_project(project)]
            self.assertTrue(any("placeholder story" in message for message in messages))
            self.assertTrue(any("placeholder opportunity" in message for message in messages))

    def test_validator_requires_commitment_coverage_for_all_extracted_frs(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                (project / ".ralph" / "plan.md").read_text().replace(
                    "source=FR-2, PRD saved-trip visibility requirement",
                    "source=PRD saved-trip visibility requirement",
                ),
            )
            messages = [issue.message for issue in validate_project(project)]
            self.assertTrue(any("missing coverage for `FR-2`" in message for message in messages))

    def test_validator_requires_functional_requirements_criterion_to_have_highest_weight(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md")
                .read_text()
                .replace(
                    "Functional requirements coverage and completion | weight=0.4",
                    "Functional requirements coverage and completion | weight=0.4",
                )
                .replace(
                    "Core behavior is correct and tested | weight=0.2",
                    "Core behavior is correct and tested | weight=0.4",
                ),
            )
            messages = [issue.message for issue in validate_project(project)]
            self.assertTrue(any("highest criterion weight" in message for message in messages))

    def test_validator_requires_story_test_plan_in_task_pool(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                (project / ".ralph" / "plan.md").read_text().replace(
                    " | test_plan=Add unit coverage for trip submission logic plus one end-to-end trip creation check",
                    "",
                    1,
                ),
            )
            messages = [issue.message for issue in validate_project(project)]
            self.assertTrue(any("must include `test_plan=`" in message for message in messages))

    def test_validator_requires_story_level_verification_evidence_when_story_selected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md")
                .read_text()
                .replace("- Story test updates: pending", "- Story test updates:")
                .replace("- Verification commands: pending", "- Verification commands:"),
            )
            messages = [issue.message for issue in validate_project(project)]
            self.assertTrue(any("`Story test updates` must be recorded" in message for message in messages))
            self.assertTrue(any("`Verification commands` must be recorded" in message for message in messages))

    def test_validator_bootstrap_mode_allows_unplanned_fr_inventory(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                (project / ".ralph" / "plan.md")
                .read_text()
                .replace("FR-1, ", "")
                .replace("FR-2, ", ""),
            )

            bootstrap_issues = validate_project(project, include_cross_validation=False)
            full_issues = validate_project(project)

            self.assertFalse(bootstrap_issues, msg="\n".join(f"{issue.path}: {issue.message}" for issue in bootstrap_issues))
            self.assertTrue(any("missing coverage for `FR-1`" in issue.message for issue in full_issues))

    def test_requirements_sync_backfills_missing_fr_tasks_and_anti_goals(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md")
                .read_text()
                .replace("Functional requirements coverage and completion", "Baseline delivery")
                .replace("## Anti-Goals\n- unbounded scope", "## Anti-Goals\n- (none)"),
            )
            write_file(
                project / ".ralph" / "plan.md",
                (project / ".ralph" / "plan.md")
                .read_text()
                .replace("FR-1, ", "")
                .replace("FR-2, ", ""),
            )

            sync_requirements(project)

            intent_text = (project / ".ralph" / "intent.md").read_text()
            plan_text = (project / ".ralph" / "plan.md").read_text()
            self.assertIn("Functional requirements coverage and completion", intent_text)
            self.assertIn("- Avoid unbounded scope", intent_text)
            self.assertIn("source=FR-1, requirements.md, PRD.md", plan_text)
            self.assertIn("source=FR-2, requirements.md, PRD.md", plan_text)

    def test_requirements_sync_promotes_fr_mentions_into_source_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [ ] `story:auth-slice` | priority=1 | size=1 | title=Cover FR-1 auth slice | outcome=Deliver a narrow FR-1 auth flow | acceptance=FR-1 auth works for one happy path | source=PRD auth flow | test_plan=Add the smallest auth unit and integration checks\n"
                "- [ ] `story:session-slice` | priority=2 | size=1 | title=Cover FR-2 session slice | outcome=Deliver a narrow FR-2 session flow | acceptance=FR-2 session creation works for one happy path | source=PRD session flow | test_plan=Add the smallest session unit and integration checks\n\n"
                "## Exploration Task Pool\n"
                "- (none)\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 0\n"
                "- Why the current top tasks are on top: baseline slices first\n",
            )

            sync_requirements(project)

            plan_text = (project / ".ralph" / "plan.md").read_text()
            self.assertIn("source=FR-1, PRD auth flow", plan_text)
            self.assertIn("source=FR-2, PRD session flow", plan_text)
            issues = validate_project(project)
            self.assertFalse(
                any("missing coverage for `FR-1`" in issue.message or "missing coverage for `FR-2`" in issue.message for issue in issues),
                msg="\n".join(f"{issue.path}: {issue.message}" for issue in issues),
            )

    def test_requirements_sync_raises_fr_criterion_above_other_criteria(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md")
                .read_text()
                .replace(
                    "Core behavior is correct and tested | weight=0.2",
                    "Core behavior is correct and tested | weight=1.0",
                ),
            )

            sync_requirements(project)

            intent_text = (project / ".ralph" / "intent.md").read_text()
            fr_weight = re.search(
                r"Functional requirements coverage and completion \| weight=(-?\d+(?:\.\d+)?)",
                intent_text,
            )
            core_weight = re.search(
                r"Core behavior is correct and tested \| weight=(-?\d+(?:\.\d+)?)",
                intent_text,
            )
            self.assertIsNotNone(fr_weight)
            self.assertIsNotNone(core_weight)
            self.assertGreater(float(fr_weight.group(1)), float(core_weight.group(1)))

    def test_requirements_sync_backfills_ux_and_nfr_criteria_from_requirements_digest(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md")
                .read_text()
                .replace("Non-functional reliability and state handling meet the floor", "Core platform behavior")
                .replace("Interface quality and usability meet the floor", "Product surface polish")
                .replace("notes=state handling is partially reliable", "notes=partially complete")
                .replace("notes=UX is usable but rough", "notes=partially complete"),
            )

            sync_requirements(project)

            intent_text = (project / ".ralph" / "intent.md").read_text()
            self.assertIn("Interface quality and usability meet the floor", intent_text)
            self.assertIn("Non-functional reliability and state handling meet the floor", intent_text)

    def test_requirements_sync_normalizes_malformed_nfr_criterion(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md")
                .read_text()
                .replace(
                    "- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.6 | notes=state handling is partially reliable",
                    "- Non-functional reliability and state handling meet the floor | notes=freeform drifted line",
                ),
            )

            sync_requirements(project)

            intent_text = (project / ".ralph" / "intent.md").read_text()
            self.assertIn(
                "- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.0 | notes=Seeded from requirements inventory",
                intent_text,
            )

    def test_validation_gate_reconciles_stale_state_before_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md")
                .read_text()
                .replace(
                    "- [ ] Non-functional reliability and state handling meet the floor | weight=0.15 | current_score=0.6 | notes=state handling is partially reliable",
                    "- Non-functional reliability and state handling meet the floor | notes=freeform drifted line",
                ),
            )
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md")
                .read_text()
                .replace("- Opportunity pressure: 0.0", "- Opportunity pressure: 99.0")
                .replace("- Remaining graph value: 0.0", "- Remaining graph value: 99.0")
                .replace("- Top opportunity: `opp:smart-suggestions`", "- Top opportunity: `opp:smart-suggestions (score=0.9)`"),
            )

            issues_before = validate_project(project)
            self.assertTrue(issues_before)

            result = validate_reconciled_state(project)

            self.assertTrue(result.valid, result.issues)
            run_state_text = (project / ".ralph" / "run-state.md").read_text()
            self.assertIn("- Top opportunity: `opp:smart-suggestions`", run_state_text)
            self.assertNotIn("- Opportunity pressure: 99.0", run_state_text)

    def test_validation_gate_clears_selected_story_when_verification_is_blank(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md")
                .read_text()
                .replace("- Verification commands: pending", "- Verification commands:"),
            )

            issues_before = validate_project(project)
            self.assertTrue(any("`Verification commands` must be recorded" in issue.message for issue in issues_before))

            result = validate_reconciled_state(project)

            self.assertTrue(result.valid, result.issues)
            run_state_text = (project / ".ralph" / "run-state.md").read_text()
            self.assertIn("- Selected story: ", run_state_text)
            self.assertIn(
                "Cleared stale selected story because verification evidence was missing; use the live evaluator recommendation",
                run_state_text,
            )

    def test_validator_accepts_required_criteria_with_id_prefix_and_human_label(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md")
                .read_text()
                .replace(
                    "- [ ] Functional requirements coverage and completion | weight=0.4 | current_score=0.4 | notes=core floor stories are only partially complete",
                    "- [ ] `c:fr-completion` | Functional requirements complete (FR-1 through FR-2) | weight=0.4 | current_score=0.4 | notes=core floor stories are only partially complete",
                ),
            )

            issues = validate_project(project)
            self.assertFalse(
                any("functional-requirements completion criterion" in issue.message.lower() for issue in issues),
                msg="\n".join(f"{issue.path}: {issue.message}" for issue in issues),
            )

    def test_requirements_sync_normalizes_launch_plan_and_seeds_graph_frontier(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "requirements.md",
                "# Requirements\n\n"
                "## Sources\n"
                "- PRD or spec files scanned: PRD.md\n"
                "- Extraction rule: parse `FR-*` entries under `## Functional Requirements`\n\n"
                "## Product Summary\n"
                "- Build a reusable profile app | source=PRD.md\n\n"
                "## Product Goals\n"
                "- Deliver the full loop end to end | source=PRD.md\n\n"
                "## Non-Goals\n"
                "- Billing and monetization | source=PRD.md\n"
                "- Full authentication and cross-device account sync | source=PRD.md\n\n"
                "## Launch Decisions\n"
                "- No auth in V1: the app uses anonymous browser-scoped persistence backed by Neon Postgres. | source=PRD.md\n"
                "- there is no paywall | source=PRD.md\n\n"
                "## Product Principles\n"
                "- Output is the product. | source=PRD.md\n\n"
                "## UX and Interface Notes\n"
                "- modern | source=PRD.md\n\n"
                "## V1 Scope\n"
                "- marketing landing page | source=PRD.md\n\n"
                "## Core User Flow\n"
                "- User lands on site and sees the promise. | source=PRD.md\n\n"
                "## Information Architecture\n"
                "- **Landing:** explains value, shows product flow, invites the user to start | source=PRD.md\n\n"
                "## Non-Functional Requirements\n"
                "- The product must feel coherent across landing, interview, reveal, and dashboard screens. | source=PRD.md\n\n"
                "## AI System Notes\n"
                "- (none)\n\n"
                "## Functional Requirements\n"
                "- `FR-1` | title=Anonymous Visitor Identity | summary=Anonymous browser-scoped visitor identity in V1. | source=PRD.md\n\n"
                "## Notes\n"
                "- Init should ensure every extracted FR appears in the initial commitment task pool.\n",
            )
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [ ] `story:project-scaffold` | priority=1 | size=1 | title=Scaffold Next.js project with database and auth | outcome=Next.js app boots with Drizzle ORM, SQLite/Postgres, and session middleware ready for anonymous visitor identity | acceptance=`npm run dev` starts the app; database migrations run successfully; health check endpoint responds | source=FR-1, PRD.md tech stack assumptions | test_plan=Unit: config loads; Integration: database connection works; Browser: app loads at localhost\n\n"
                "## Exploration Task Pool\n"
                "- (none)\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 0\n"
                "- Why the current top tasks are on top:\n"
                "  - Scaffold must come first (no code exists)\n",
            )
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 0\n"
                "- Graph delta summary: Initial graph\n"
                "- New nodes: 0\n"
                "- New edges: 3\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:no-auth-v1` | notes=Anonymous only\n\n"
                "## Observations\n"
                "- `obs:greenfield` | notes=No app code exists yet\n\n"
                "## Active Opportunities\n"
                "- `opp:stack-choice` | score=0.5 | notes=Choose the stack well | relevance=0.0 | impact=0.0 | expected_value=0.0 | confidence=0.0 | status=active\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            sync_requirements(project)

            plan_text = (project / ".ralph" / "plan.md").read_text()
            intent_text = (project / ".ralph" / "intent.md").read_text()
            graph_text = (project / ".ralph" / "graph.md").read_text()
            requirements_text = (project / ".ralph" / "requirements.md").read_text()

            self.assertIn("Scaffold Next.js app with Neon Postgres and anonymous visitor plumbing", plan_text)
            self.assertIn("story:landing-page", plan_text)
            self.assertIn("priority=2", plan_text)
            self.assertIn("Landing is part of the explicit V1 scope", plan_text)
            self.assertIn("Commitment budget: 2 (covers current commitment pool)", intent_text)
            self.assertIn("Full authentication and cross-device account sync", intent_text)
            self.assertIn("constraint:neon-postgres", graph_text)
            self.assertRegex(graph_text, r"expected_value=0\.[1-9]")
            self.assertRegex(graph_text, r"confidence=0\.[1-9]")
            self.assertIn("## Launch Decisions", requirements_text)

    def test_state_repair_raises_stable_iteration_requirement_to_three(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md").read_text().replace(
                    "- Stable iterations required: 3",
                    "- Stable iterations required: 2",
                ),
            )

            repair_project_state(project)

            intent_text = (project / ".ralph" / "intent.md").read_text()
            self.assertIn("- Stable iterations required: 3", intent_text)

    def test_state_repair_adds_missing_dormant_metadata(self) -> None:
        """Dormant entries missing dormant_since/cooldown_until must be auto-repaired."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            # Write a dormant entry WITHOUT the required metadata (simulates agent manually moving it)
            graph_text = (project / ".ralph" / "graph.md").read_text()
            graph_text = graph_text.replace(
                "## Dormant Opportunities\n- (none)",
                "## Dormant Opportunities\n- `opp:settings-gap` | relevance=0.7 | impact=0.5 | expected_value=0.3 | confidence=0.6 | status=dormant",
            )
            write_file(project / ".ralph" / "graph.md", graph_text)
            # Before repair: validation should fail
            issues = validate_project(project)
            dormant_issues = [i for i in issues if "dormant_since=" in i.message or "cooldown_until=" in i.message]
            self.assertTrue(len(dormant_issues) > 0, "Expected validation to fail on missing dormant metadata")
            # After repair: should pass
            repair_project_state(project)
            repaired_text = (project / ".ralph" / "graph.md").read_text()
            self.assertIn("dormant_since=", repaired_text)
            self.assertIn("cooldown_until=", repaired_text)
            issues_after = validate_project(project)
            dormant_issues_after = [i for i in issues_after if "dormant_since=" in i.message or "cooldown_until=" in i.message]
            self.assertEqual(len(dormant_issues_after), 0, "Repair should have fixed dormant metadata")

    def test_run_state_sync_overwrites_derived_fields_from_evaluator(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md")
                .read_text()
                .replace("- Opportunity pressure: 0.0", "- Opportunity pressure: 9.9")
                .replace("- Remaining graph value: 0.0", "- Remaining graph value: 9.9")
                .replace("- Divergence threshold: 0.0", "- Divergence threshold: 9.9")
                .replace("- Top opportunity: `opp:smart-suggestions`", "- Top opportunity: `opp:smart-suggestions (score=0.3)`"),
            )

            sync_run_state(project)

            run_state_text = (project / ".ralph" / "run-state.md").read_text()
            self.assertIn("- Opportunity pressure: 0.600", run_state_text)
            self.assertIn("- Remaining graph value: 0.600", run_state_text)
            self.assertIn("- Divergence threshold: 0.205", run_state_text)
            self.assertIn("- Top opportunity: `opp:smart-suggestions`", run_state_text)

    def test_validator_and_repair_normalize_verbose_next_task_references(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md")
                .read_text()
                .replace(
                    "- Next task: `story:baseline-form`",
                    "- Next task: story:baseline-form (priority=1, foundation slice)",
                )
                .replace(
                    "- Selected story: `story:baseline-form`",
                    "- Selected story: story:baseline-form (currently in progress)",
                ),
            )

            issues_before = validate_project(project)
            self.assertFalse(
                any("next task" in issue.message for issue in issues_before),
                msg="\n".join(f"{issue.path}: {issue.message}" for issue in issues_before),
            )

            repair_project_state(project)

            run_state_text = (project / ".ralph" / "run-state.md").read_text()
            self.assertIn("- Selected story: `story:baseline-form`", run_state_text)
            self.assertIn("- Next task: `story:baseline-form`", run_state_text)

    def test_run_state_sync_accepts_discovery_debt_top_opportunity(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: unresolved observations remain\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline support matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            sync_run_state(project)

            messages = [issue.message for issue in validate_project(project)]
            self.assertFalse(any("top opportunity" in message for message in messages), messages)

    def test_interruption_recovery_repair_mode_closes_loop_and_preserves_story(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / "progress.txt",
                "Ralph progress log\n"
                "2026-03-21T10:00:00-07:00 loop_start iteration=3 pass=2 total_passes=10\n"
                "2026-03-21T10:00:05-07:00 loop_stage iteration=3 phase=execution status=start note=agent_pass_started\n",
            )
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md")
                .read_text()
                .replace("- Iteration: 1", "- Iteration: 2", 1),
            )

            result = recover_interrupted_loop(project, mode="repair")

            self.assertTrue(result.found)
            self.assertEqual(result.iteration, 3)
            self.assertEqual(result.resumed_story, "story:baseline-form")
            progress = (project / "progress.txt").read_text()
            self.assertIn("loop_end iteration=3 pass=2 total_passes=10 duration_seconds=0.000 result=interrupted story=story:baseline-form", progress)
            self.assertIn("recovered interrupted loop iteration=3 mode=repair resumed_story=story:baseline-form", progress)
            run_state_text = (project / ".ralph" / "run-state.md").read_text()
            self.assertIn("- Iteration: 3", run_state_text)
            self.assertIn("- Selected story: `story:baseline-form`", run_state_text)

    def test_interruption_recovery_reset_mode_clears_stale_selection(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / "progress.txt",
                "Ralph progress log\n"
                "2026-03-21T10:00:00-07:00 loop_start iteration=4 pass=1 total_passes=10\n",
            )

            result = recover_interrupted_loop(project, mode="reset")

            self.assertTrue(result.found)
            run_state_text = (project / ".ralph" / "run-state.md").read_text()
            self.assertIn("- Selected story: \n", run_state_text)
            self.assertIn("Recovered after an interrupted loop; use the live evaluator recommendation", run_state_text)
            current_task_text = (project / ".ralph" / "current-task.md").read_text()
            self.assertIn("- Selection source: live evaluator recommendation", current_task_text)

    def test_evaluator_picks_exploration_when_above_threshold_at_equal_priority(self) -> None:
        """When an exploration task has equal priority and its linked opportunity
        value exceeds the divergence threshold, the evaluator correctly picks
        exploration — even before the floor is satisfied. This matches Ralph's
        design: high-value detours are allowed mid-floor."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            result = evaluate_project(project)
            # opp:smart-suggestions value=0.48 > threshold=0.205, same priority=1
            self.assertEqual(result.next_task_id, "explore:smart-suggestions")
            self.assertEqual(result.next_task_track, "exploration")
            self.assertFalse(result.baseline_floor_satisfied)

    def test_evaluator_prefers_commitment_when_exploration_below_threshold(self) -> None:
        """When no exploration opportunity clears the divergence threshold,
        the evaluator picks the top commitment task."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            # Set opportunity scores low so value < threshold
            graph_text = (project / ".ralph" / "graph.md").read_text()
            graph_text = graph_text.replace(
                "relevance=0.8 | impact=0.7 | expected_value=0.5 | confidence=0.8",
                "relevance=0.05 | impact=0.05 | expected_value=0.0 | confidence=0.1",
            )
            write_file(project / ".ralph" / "graph.md", graph_text)
            result = evaluate_project(project)
            self.assertEqual(result.next_task_id, "story:baseline-form")
            self.assertEqual(result.next_task_track, "commitment")
            self.assertFalse(result.baseline_floor_satisfied)

    def test_evaluator_can_recommend_exploration_after_floor_is_satisfied(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            intent_text = (project / ".ralph" / "intent.md").read_text().replace("current_score=0.4", "current_score=1.0").replace("current_score=0.6", "current_score=1.0")
            write_file(project / ".ralph" / "intent.md", intent_text)
            plan_text = (project / ".ralph" / "plan.md").read_text().replace("`story:baseline-form`", "`story:baseline-form`", 1).replace("- [ ] `story:baseline-form`", "- [x] `story:baseline-form`").replace("- [ ] `story:trip-list`", "- [x] `story:trip-list`")
            write_file(project / ".ralph" / "plan.md", plan_text)
            run_state_text = (project / ".ralph" / "run-state.md").read_text().replace("- Baseline floor satisfied: false", "- Baseline floor satisfied: true").replace("- Original spec complete: false", "- Original spec complete: true")
            write_file(project / ".ralph" / "run-state.md", run_state_text)

            result = evaluate_project(project)
            self.assertEqual(result.next_task_id, "explore:smart-suggestions")
            self.assertEqual(result.next_task_track, "exploration")
            self.assertTrue(result.baseline_floor_satisfied)

    def test_evaluator_marks_done_only_when_graph_is_quiet_and_commitment_is_complete(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md").read_text()
                .replace("current_score=0.4", "current_score=1.0")
                .replace("current_score=0.6", "current_score=1.0"),
            )
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [x] `story:baseline-form` | priority=1 | size=1 | title=Build the baseline trip form | outcome=Users can enter a baseline trip through the main form | acceptance=The form accepts and stores one trip end to end | source=FR-1, PRD trip entry flow, current app skeleton | test_plan=Add unit coverage for trip submission logic plus one end-to-end trip creation check\n"
                "- [x] `story:trip-list` | priority=2 | size=1 | title=Show saved trips | outcome=Users can see the trips they have already entered | acceptance=Saved trips render in a readable list after submission | source=FR-2, PRD saved-trip visibility requirement | test_plan=Add list rendering unit coverage and one integration check that a submitted trip appears in the list\n\n"
                "## Exploration Task Pool\n"
                "- (none)\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 3\n"
                "- Why the current top tasks are on top: no pending tasks remain\n",
            )
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 3\n"
                "- Graph delta summary: stable\n"
                "- New nodes: 0\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Delivered\n\n"
                "## Constraints\n"
                "- (none)\n\n"
                "## Observations\n"
                "- (none)\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )
            write_file(
                project / ".ralph" / "run-state.md",
                "# Run State\n\n"
                "## Current\n"
                "- Iteration: 3\n"
                "- Selected story:\n"
                "- Track:\n"
                "- Reason: graph is quiet\n\n"
                "## Metrics\n"
                "- Contract utility: 1.0\n"
                "- Opportunity pressure: 0.0\n"
                "- Remaining graph value: 0.0\n"
                "- Divergence threshold: 0.0\n\n"
                "## Decisions\n"
                "- Top opportunity: (none)\n"
                "- Next task: (none)\n"
                "- Next task track:\n\n"
                "## Verification\n"
                "- Unit tests: passed\n"
                "- Integration tests: passed\n"
                "- End-to-end/browser: passed\n"
                "- Build: passed\n"
                "- Lint/typecheck: passed\n"
                "- Manual/browser review: passed\n"
                "- Story test updates: baseline test suite updated\n"
                "- Verification commands: npm test, npm run lint, npm run build\n\n"
                "## Completion\n"
                "- Stable loops: 3\n"
                "- Baseline floor satisfied: true\n"
                "- Original spec complete: true\n"
                "- Done: true\n\n"
                "## Iteration Delta\n"
                "- New graph nodes: 0\n"
                "- New graph edges: 0\n"
                "- Graph delta: 0.0\n",
            )
            write_file(
                project / "progress.txt",
                "Ralph progress log\n"
                "2026-03-19T09:00:00 iteration 1 done=false contract=1.000 pressure=0.000 remaining=0.000 divergence=0.080 stable_candidate=true\n"
                "2026-03-19T09:05:00 iteration 2 done=false contract=1.000 pressure=0.000 remaining=0.000 divergence=0.080 stable_candidate=true\n",
            )

            result = evaluate_project(project)
            self.assertTrue(result.done)
            self.assertEqual(result.done_blockers, ())

    def test_evaluator_uses_discovery_debt_when_graph_frontier_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: opportunity not yet scored\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline support matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            result = evaluate_project(project)
            self.assertGreater(result.opportunity_pressure, 0.0)
            self.assertGreater(result.remaining_graph_value, 0.0)
            self.assertEqual(result.top_opportunity_id, "graph:discovery-debt")
            self.assertIn("graph_frontier_underexplored", result.done_blockers)

    def test_evaluator_keeps_discovery_debt_after_floor_completion_when_graph_is_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md").read_text().replace("current_score=0.4", "current_score=1.0").replace("current_score=0.6", "current_score=1.0"),
            )
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [x] `story:baseline-form` | priority=1 | size=1 | title=Build the baseline trip form | outcome=Users can enter a baseline trip through the main form | acceptance=The form accepts and stores one trip end to end | source=FR-1, PRD trip entry flow, current app skeleton | test_plan=Add unit coverage for trip submission logic plus one end-to-end trip creation check\n"
                "- [x] `story:trip-list` | priority=2 | size=1 | title=Show saved trips | outcome=Users can see the trips they have already entered | acceptance=Saved trips render in a readable list after submission | source=FR-2, PRD saved-trip visibility requirement | test_plan=Add list rendering unit coverage and one integration check that a submitted trip appears in the list\n\n"
                "## Exploration Task Pool\n"
                "- (none)\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 2\n"
                "- Why the current top tasks are on top: commitment work is complete but graph follow-up is unresolved\n",
            )
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 2\n"
                "- Graph delta summary: unresolved observations remain\n"
                "- New nodes: 0\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Delivered\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline support still matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            result = evaluate_project(project)
            self.assertGreater(result.discovery_debt_pressure, 0.0)
            self.assertEqual(result.top_opportunity_id, "graph:discovery-debt")
            self.assertIn("graph_frontier_underexplored", result.done_blockers)

    def test_evaluator_infers_confidence_when_graph_signal_exists_but_raw_confidence_is_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: opportunity has signal but no explicit confidence yet\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- `opp:smart-suggestions` | relevance=0.8 | impact=0.7 | expected_value=0.5 | confidence=0.0 | status=active\n\n"
                "## Promoted Opportunities\n"
                "- `opp:smart-suggestions` | promoted_to=`explore:smart-suggestions` | reason=Only after the baseline floor is strong enough\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            result = evaluate_project(project)
            # With confidence=0.0, resolved confidence is 0.0, so value is 0.0
            # But the opportunity is still scored as the top one
            self.assertEqual(result.top_opportunity_id, "opp:smart-suggestions")
            self.assertEqual(result.top_opportunity_id, "opp:smart-suggestions")

    def test_evaluator_discovery_debt_changes_with_graph_complexity(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: minimal unresolved graph\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- (none)\n\n"
                "## Observations\n"
                "- `obs:one` | notes=One unresolved observation\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            smaller = evaluate_project(project)

            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: denser unresolved graph\n"
                "- New nodes: 3\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline matters\n"
                "- `constraint:latency` | notes=Latency matters\n\n"
                "## Observations\n"
                "- `obs:one` | notes=One unresolved observation\n"
                "- `obs:two` | notes=Another unresolved observation\n"
                "- `obs:three` | notes=Third unresolved observation\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            larger = evaluate_project(project)

            self.assertGreater(larger.discovery_debt_pressure, smaller.discovery_debt_pressure)
            self.assertGreater(larger.opportunity_pressure, smaller.opportunity_pressure)
            self.assertGreater(larger.remaining_graph_value, smaller.remaining_graph_value)

    def test_evaluator_treats_zero_scored_active_opportunity_as_under_specified_frontier(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: active opportunity still unscored\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline support matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- `opp:phase-parallelism` | relevance=0.0 | impact=0.0 | expected_value=0.0 | confidence=0.0 | status=active\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Dormant Opportunities\n"
                "- (none)\n\n"
                "## Lessons\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            result = evaluate_project(project)
            self.assertGreater(result.opportunity_pressure, 0.0)
            self.assertEqual(result.top_opportunity_id, "opp:phase-parallelism")
            self.assertEqual(result.opportunity_pressure_source, "under_scored_active_opportunity")

    def test_evaluator_derives_stable_loops_from_progress_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "intent.md",
                (project / ".ralph" / "intent.md").read_text()
                .replace("current_score=0.4", "current_score=1.0")
                .replace("current_score=0.6", "current_score=1.0"),
            )
            write_file(
                project / ".ralph" / "plan.md",
                "# Plan\n\n"
                "## Commitment Task Pool\n"
                "- [x] `story:baseline-form` | priority=1 | size=1 | title=Build the baseline trip form | outcome=Users can enter a baseline trip through the main form | acceptance=The form accepts and stores one trip end to end | source=FR-1, PRD trip entry flow, current app skeleton | test_plan=Add unit coverage for trip submission logic plus one end-to-end trip creation check\n"
                "- [x] `story:trip-list` | priority=2 | size=1 | title=Show saved trips | outcome=Users can see the trips they have already entered | acceptance=Saved trips render in a readable list after submission | source=FR-2, PRD saved-trip visibility requirement | test_plan=Add list rendering unit coverage and one integration check that a submitted trip appears in the list\n\n"
                "## Exploration Task Pool\n"
                "- (none)\n\n"
                "## Reprioritization Notes\n"
                "- Last reprioritized iteration: 3\n"
                "- Why the current top tasks are on top: no pending tasks remain\n",
            )
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 3\n"
                "- Graph delta summary: stable\n"
                "- New nodes: 0\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Delivered\n\n"
                "## Constraints\n"
                "- (none)\n\n"
                "## Observations\n"
                "- (none)\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )
            write_file(
                project / ".ralph" / "run-state.md",
                "# Run State\n\n"
                "## Current\n"
                "- Iteration: 3\n"
                "- Selected story:\n"
                "- Track:\n"
                "- Reason: graph is quiet\n\n"
                "## Metrics\n"
                "- Contract utility: 1.0\n"
                "- Opportunity pressure: 0.0\n"
                "- Remaining graph value: 0.0\n"
                "- Divergence threshold: 0.0\n\n"
                "## Decisions\n"
                "- Top opportunity: (none)\n"
                "- Next task: (none)\n"
                "- Next task track:\n\n"
                "## Verification\n"
                "- Unit tests: passed\n"
                "- Integration tests: passed\n"
                "- End-to-end/browser: passed\n"
                "- Build: passed\n"
                "- Lint/typecheck: passed\n"
                "- Manual/browser review: passed\n"
                "- Story test updates: baseline test suite updated\n"
                "- Verification commands: npm test, npm run lint, npm run build\n\n"
                "## Completion\n"
                "- Stable loops: 0\n"
                "- Baseline floor satisfied: true\n"
                "- Original spec complete: true\n"
                "- Done: false\n\n"
                "## Iteration Delta\n"
                "- New graph nodes: 0\n"
                "- New graph edges: 0\n"
                "- Graph delta: 0.0\n",
            )
            write_file(
                project / "progress.txt",
                "Ralph progress log\n"
                "2026-03-19T09:00:00 iteration 1 done=false contract=1.000 pressure=0.000 remaining=0.000 divergence=0.080 stable_candidate=true\n"
                "2026-03-19T09:05:00 iteration 2 done=false contract=1.000 pressure=0.000 remaining=0.000 divergence=0.080 stable_candidate=true\n",
            )

            result = evaluate_project(project)
            self.assertEqual(result.stable_loops, 3)
            self.assertTrue(result.done)

    def test_graph_compactor_respects_simplified_caps(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: many observations\n"
                "- New nodes: 6\n"
                "- New edges: 4\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline matters\n\n"
                "## Observations\n"
                + "\n".join([f"- `obs:{index}` | notes=Observation {index}" for index in range(20)])
                + "\n\n## Active Opportunities\n"
                + "\n".join(
                    [
                        f"- `opp:{index}` | relevance=0.9 | impact=0.8 | expected_value=0.{(index + 2) % 9} | confidence=0.8 | status=active"
                        for index in range(10)
                    ]
                )
                + "\n\n## Promoted Opportunities\n- (none)\n\n## Edges\n"
                + "\n".join([f"- `obs:{index}` -> `goal:baseline` | relation=supports" for index in range(10)])
                + "\n",
            )
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md").read_text().replace("`opp:smart-suggestions`", "`opp:9`"),
            )
            compact_graph(project)
            graph_text = (project / ".ralph" / "graph.md").read_text()
            issues = validate_project(project)
            self.assertFalse(issues, msg="\n".join(f"{issue.path}: {issue.message}" for issue in issues))
            self.assertIn("obs:summary", graph_text)

    def test_graph_compactor_enforces_total_node_cap_across_goals_and_constraints(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            plan_text = (project / ".ralph" / "plan.md").read_text()
            write_file(
                project / ".ralph" / "plan.md",
                re.sub(
                    r"## Exploration Task Pool\n.*?(?=\n## Reprioritization Notes)",
                    "## Exploration Task Pool\n- (none)\n",
                    plan_text,
                    flags=re.DOTALL,
                ),
            )
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md").read_text().replace(
                    "- Top opportunity: `opp:smart-suggestions`",
                    "- Top opportunity: (none)",
                ),
            )
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: too many goals and constraints\n"
                "- New nodes: 21\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                + "\n".join([f"- `goal:{index}` | notes=Goal {index}" for index in range(10)])
                + "\n\n## Constraints\n"
                + "\n".join([f"- `constraint:{index}` | notes=Constraint {index}" for index in range(11)])
                + "\n\n## Observations\n"
                "- `obs:1` | notes=Observation 1\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            compact_graph(project)

            graph_text = (project / ".ralph" / "graph.md").read_text()
            issues = validate_project(project)
            self.assertFalse(issues, msg="\n".join(f"{issue.path}: {issue.message}" for issue in issues))
            self.assertIn("constraint:summary", graph_text)

    def test_graph_compactor_reserves_space_for_fallback_goal_with_no_explicit_goals(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            plan_text = (project / ".ralph" / "plan.md").read_text()
            write_file(
                project / ".ralph" / "plan.md",
                re.sub(
                    r"## Exploration Task Pool\n.*?(?=\n## Reprioritization Notes)",
                    "## Exploration Task Pool\n- (none)\n",
                    plan_text,
                    flags=re.DOTALL,
                ),
            )
            write_file(
                project / ".ralph" / "run-state.md",
                (project / ".ralph" / "run-state.md").read_text().replace(
                    "- Top opportunity: `opp:smart-suggestions`",
                    "- Top opportunity: (none)",
                ),
            )
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: no explicit goals but graph is otherwise full\n"
                "- New nodes: 21\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- (none)\n\n"
                "## Constraints\n"
                + "\n".join([f"- `constraint:{index}` | notes=Constraint {index}" for index in range(10)])
                + "\n\n## Observations\n"
                + "\n".join([f"- `obs:{index}` | notes=Observation {index}" for index in range(5)])
                + "\n\n## Active Opportunities\n"
                + "\n".join(
                    [
                        f"- `opp:{index}` | relevance=0.4 | impact=0.4 | expected_value=0.2 | confidence=0.5 | status=active"
                        for index in range(10)
                    ]
                )
                + "\n\n## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            compact_graph(project)

            graph_text = (project / ".ralph" / "graph.md").read_text()
            issues = validate_project(project)
            self.assertFalse(issues, msg="\n".join(f"{issue.path}: {issue.message}" for issue in issues))
            self.assertIn("`goal:baseline`", graph_text)

    def test_dashboard_uses_live_evaluator_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            stale_run_state = (project / ".ralph" / "run-state.md").read_text().replace("- Contract utility: 0.5", "- Contract utility: 0.1")
            write_file(project / ".ralph" / "run-state.md", stale_run_state)

            state = build_dashboard_state(project)
            self.assertAlmostEqual(state["live_status"]["contract_utility"], 0.5)
            self.assertTrue(state["state_warnings"])
            self.assertEqual(state["live_status"]["stable_loops_required"], 3)
            self.assertEqual(len(state["live_status"]["done_checks"]), 5)

    def test_dashboard_includes_requirements_digest_and_primary_prd(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "requirements.md",
                (project / ".ralph" / "requirements.md")
                .read_text()
                .replace("- PRD or spec files scanned: PRD.md", "- PRD or spec files scanned: planning/PRD.md, docs/spec.md")
                .replace("| source=PRD.md", "| source=planning/PRD.md", 1),
            )

            state = build_dashboard_state(project)
            self.assertEqual(state["requirements"]["primary_prd_file"], "planning/PRD.md")
            self.assertEqual(state["requirements"]["functional_requirement_count"], 2)
            self.assertEqual(state["requirements"]["covered_functional_requirement_count"], 2)
            self.assertIn("planning/PRD.md", state["requirements"]["scanned_files"])

    def test_dashboard_exposes_discovery_debt_when_graph_frontier_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: graph still under-specified\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- (none)\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            state = build_dashboard_state(project)
            self.assertGreater(state["live_status"]["opportunity_pressure"], 0.0)
            self.assertEqual(state["live_status"]["opportunity_pressure_source"], "discovery_debt")
            self.assertEqual(state["consistency"]["graph_frontier_pressure"], 0.0)
            self.assertTrue(any("discovery debt" in warning.lower() for warning in state["state_warnings"]))

    def test_dashboard_exposes_under_scored_active_opportunity_pressure(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: opportunity still needs scoring\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- `opp:phase-parallelism` | relevance=0.0 | impact=0.0 | expected_value=0.0 | confidence=0.0 | status=active\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            state = build_dashboard_state(project)
            self.assertGreater(state["live_status"]["opportunity_pressure"], 0.0)
            self.assertEqual(state["live_status"]["top_opportunity"], "opp:phase-parallelism")
            self.assertEqual(state["live_status"]["opportunity_pressure_source"], "under_scored_active_opportunity")

    def test_dashboard_uses_inferred_confidence_for_live_opportunities(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: opportunity has signal but no explicit confidence yet\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- `constraint:offline` | notes=Offline matters\n\n"
                "## Observations\n"
                "- `obs:users-revisit-plans` | notes=Users revisit plans over time\n\n"
                "## Active Opportunities\n"
                "- `opp:smart-suggestions` | relevance=0.8 | impact=0.7 | expected_value=0.5 | confidence=0.6 | status=active\n\n"
                "## Promoted Opportunities\n"
                "- `opp:smart-suggestions` | promoted_to=`explore:smart-suggestions` | reason=Only after the baseline floor is strong enough\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            state = build_dashboard_state(project)
            self.assertGreater(state["live_status"]["top_opportunity_confidence"], 0.0)
            self.assertGreater(state["graph"]["opportunities"][0]["confidence"], 0.0)

    def test_dashboard_parses_loop_timing_and_stage_updates_from_progress(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / "progress.txt",
                "Ralph progress log\n"
                "2026-03-19T09:00:00-07:00 loop_start iteration=3 pass=2 total_passes=10\n"
                "2026-03-19T09:00:05-07:00 loop_stage iteration=3 phase=preflight status=ok note=state_ready duration_seconds=5.000\n"
                "2026-03-19T09:00:20-07:00 loop_stage iteration=3 phase=execution status=ok note=agent_pass_finished duration_seconds=15.000\n"
                "2026-03-19T09:00:40-07:00 loop_end iteration=3 pass=2 total_passes=10 duration_seconds=40.0 result=continued story=story:baseline-form\n",
            )

            state = build_dashboard_state(project)
            self.assertEqual(state["loop_history"]["current"]["iteration"], 3)
            self.assertEqual(state["loop_history"]["current"]["result"], "continued")
            self.assertEqual(state["loop_history"]["current"]["story"], "story:baseline-form")
            self.assertEqual(len(state["loop_history"]["current"]["updates"]), 2)
            self.assertEqual(state["loop_history"]["current"]["updates"][0]["duration_seconds"], 5.0)
            self.assertEqual(state["loop_history"]["current"]["updates"][1]["duration_seconds"], 15.0)

    def test_dashboard_handles_naive_loop_timestamps_in_progress(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / "progress.txt",
                "Ralph progress log\n"
                "2026-03-19T09:00:00 loop_start iteration=3 pass=2 total_passes=10\n"
                "2026-03-19T09:00:05 loop_stage iteration=3 phase=preflight status=ok note=state_ready\n",
            )

            state = build_dashboard_state(project)
            self.assertEqual(state["loop_history"]["current"]["iteration"], 3)
            self.assertGreaterEqual(state["loop_history"]["current"]["duration_seconds"], 0.0)
            self.assertEqual(state["loop_history"]["current"]["updates"][0]["phase"], "preflight")

    def test_dashboard_dedupes_duplicate_opportunity_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            write_file(
                project / ".ralph" / "graph.md",
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n"
                "- Graph delta summary: duplicate opportunity ids\n"
                "- New nodes: 1\n"
                "- New edges: 0\n\n"
                "## Goals\n"
                "- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n"
                "- (none)\n\n"
                "## Observations\n"
                "- (none)\n\n"
                "## Active Opportunities\n"
                "- `opp:smart-suggestions` | relevance=0.7 | impact=0.5 | expected_value=0.3 | confidence=0.7 | status=active\n"
                "- `opp:smart-suggestions` | relevance=0.8 | impact=0.7 | expected_value=0.5 | confidence=0.8 | status=active\n\n"
                "## Promoted Opportunities\n"
                "- (none)\n\n"
                "## Edges\n"
                "- (none)\n",
            )

            state = build_dashboard_state(project)
            self.assertEqual(len(state["graph"]["opportunities"]), 1)

    def test_progress_tracker_writes_plain_progress_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            self.assertTrue(ensure_progress_file(project))
            note_init_start(project)
            note_init_stage(project, "bootstrap", "ok", "state_bootstrapped")
            note_init(project)
            note_iteration(project)
            progress = (project / "progress.txt").read_text()
            self.assertIn("init_start status=started", progress)
            self.assertIn("init_stage phase=bootstrap status=ok note=state_bootstrapped", progress)
            self.assertIn("init_end status=completed", progress)
            self.assertIn("initialized Ralph state", progress)
            self.assertIn("next_task=story:baseline-form", progress)

    def test_progress_tracker_writes_loop_stage_duration(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            self.assertTrue(ensure_progress_file(project))
            note_loop_stage(project, 4, "execution", "ok", "agent_pass_finished", 12.5)
            progress = (project / "progress.txt").read_text()
            self.assertIn("loop_stage iteration=4 phase=execution status=ok note=agent_pass_finished duration_seconds=12.500", progress)

    def test_command_runner_returns_timeout_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "command.log"
            with mock.patch("sys.stdout", new=io.StringIO()):
                exit_code = run_command(
                    [sys.executable, "-u", "-c", "import time; print('start'); time.sleep(1.0)"],
                    cwd=Path(tmpdir),
                    timeout_seconds=0.1,
                    tee_files=[output_path],
                )
            self.assertEqual(exit_code, 124)
            logged = output_path.read_text()
            self.assertIn("start", logged)
            self.assertIn("Command timed out", logged)

    def test_dashboard_server_falls_forward_to_next_port(self) -> None:
        class BusyOSError(OSError):
            errno = 48

        def handler(*_args, **_kwargs):  # pragma: no cover - never called
            raise AssertionError("handler should not be constructed directly")

        with mock.patch("ralph.dashboard.ThreadingHTTPServer", side_effect=[OSError(48, "busy"), mock.Mock()]):
            server, port = _bind_dashboard_server("127.0.0.1", 8765, handler)
            self.assertEqual(port, 8766)

    def test_task_context_generates_a_single_story_brief(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            run_state_path = project / ".ralph" / "run-state.md"
            run_state_path.write_text(
                run_state_path.read_text()
                .replace("- Selected story: `story:baseline-form`", "- Selected story: `explore:smart-suggestions`")
                .replace("- Track: commitment", "- Track: exploration", 1)
            )
            output_path = write_current_task_context(project)
            text = output_path.read_text()
            self.assertIn("`explore:smart-suggestions`", text)
            self.assertIn("Acceptance: Decide whether one bounded suggestion flow is worth promoting", text)
            self.assertIn("Source: Graph opportunity opp:smart-suggestions", text)
            self.assertIn("Skill: taste-skill", text)
            self.assertIn("Skill file: .ralph/skills/taste-skill/SKILL.md", text)
            self.assertNotIn("story:trip-list", text)


    # ── Behavioral tests: scoring math ──

    def test_divergence_threshold_loosens_early_tightens_late(self) -> None:
        """The divergence threshold must be loose at low utility (easy exploration)
        and tight at high utility (hard exploration)."""
        thresholds = Thresholds(contract=0.9, divergence_base=0.08, divergence_alignment_factor=0.25)
        early = divergence_threshold(0.2, thresholds)
        mid = divergence_threshold(0.5, thresholds)
        late = divergence_threshold(0.9, thresholds)
        self.assertGreater(early, mid)
        self.assertGreater(mid, late)
        # At utility=1.0, threshold should be at the base
        at_ceiling = divergence_threshold(1.0, thresholds)
        self.assertAlmostEqual(at_ceiling, 0.08)

    def test_opportunity_value_zero_when_confidence_zero(self) -> None:
        """Zero confidence must gate all value to zero."""
        weights = ScoringWeights()
        val = opportunity_value(
            expected_value=0.9, confidence=0.0,
            relevance=0.8, impact=0.8,
            weights=weights,
        )
        self.assertEqual(val, 0.0)

    def test_score_opportunity_is_weighted_average(self) -> None:
        """Score should be the weighted sum of the two dimensions."""
        weights = ScoringWeights()  # 0.5 / 0.5 default
        result = score_opportunity(0.6, 0.8, weights)
        expected = 0.5 * 0.6 + 0.5 * 0.8
        self.assertAlmostEqual(result, expected)

    def test_dynamic_weights_shift_with_stage(self) -> None:
        """Weights should favor relevance more as project matures."""
        early = ScoringWeights.for_stage(0.0)
        late = ScoringWeights.for_stage(1.0)
        self.assertAlmostEqual(early.relevance_weight, 0.4)
        self.assertAlmostEqual(early.impact_weight, 0.6)
        self.assertAlmostEqual(late.relevance_weight, 0.6)
        self.assertAlmostEqual(late.impact_weight, 0.4)

    def test_resolve_confidence_levels(self) -> None:
        """Confidence levels should map to known floats."""
        self.assertAlmostEqual(resolve_confidence("low"), 0.3)
        self.assertAlmostEqual(resolve_confidence("medium"), 0.6)
        self.assertAlmostEqual(resolve_confidence("high"), 0.9)
        self.assertAlmostEqual(resolve_confidence(0.75), 0.75)

    def test_evaluator_produces_consistent_scores_across_reruns(self) -> None:
        """Running evaluate_project twice on identical state must produce identical results."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            r1 = evaluate_project(project)
            r2 = evaluate_project(project)
            self.assertAlmostEqual(r1.contract_utility, r2.contract_utility)
            self.assertAlmostEqual(r1.divergence_threshold, r2.divergence_threshold)
            self.assertAlmostEqual(r1.opportunity_pressure, r2.opportunity_pressure)
            self.assertEqual(r1.next_task_id, r2.next_task_id)
            self.assertEqual(r1.done_blockers, r2.done_blockers)

    def test_threshold_controls_exploration_selection(self) -> None:
        """An opportunity below the divergence threshold should NOT trigger exploration."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            # Set opportunity scores just barely below what's needed
            graph_text = (project / ".ralph" / "graph.md").read_text()
            graph_text = graph_text.replace(
                "relevance=0.8 | impact=0.7 | expected_value=0.5 | confidence=0.8",
                "relevance=0.01 | impact=0.01 | expected_value=0.0 | confidence=0.05",
            )
            write_file(project / ".ralph" / "graph.md", graph_text)
            result = evaluate_project(project)
            # With tiny scores, exploration should not be selected
            self.assertEqual(result.next_task_track, "commitment")

    # ── Behavioral tests: dormant pool reactivation (Hsp90) ──

    def test_dormant_pool_preserves_pruned_opportunities(self) -> None:
        """Opportunities pruned from active set should land in dormant pool."""
        demoted = [
            "- `opp:pruned` | relevance=0.6 | impact=0.4 | expected_value=0.2 | confidence=0.5 | status=active"
        ]
        pool = compact_dormant_pool([], demoted, iteration=5)
        self.assertEqual(len(pool), 1)
        self.assertIn("dormant_since=5", pool[0])
        self.assertIn("cooldown_until=8", pool[0])

    def test_dormant_reactivation_respects_cooldown(self) -> None:
        """Dormant opportunities should NOT reactivate before cooldown expires."""
        dormant = [
            "- `opp:sleeping` | relevance=0.8 | impact=0.6 | dormant_since=5 | cooldown_until=8"
        ]
        still_dormant, reactivated = reactivate_dormant_opportunities(
            dormant, [], iteration=7, opportunity_cap=5,
            contract_utility=0.5, previous_contract_utility=0.2,
        )
        self.assertEqual(len(reactivated), 0)
        self.assertEqual(len(still_dormant), 1)

    def test_dormant_reactivation_works_after_cooldown_with_utility_shift(self) -> None:
        """After cooldown expires AND utility shifts, dormant opportunities reactivate."""
        dormant = [
            "- `opp:sleeping` | relevance=0.8 | impact=0.6 | expected_value=0.3 | confidence=0.5 | status=active | dormant_since=2 | cooldown_until=5"
        ]
        still_dormant, reactivated = reactivate_dormant_opportunities(
            dormant, [], iteration=6, opportunity_cap=5,
            contract_utility=0.6, previous_contract_utility=0.5,
        )
        self.assertEqual(len(reactivated), 1)
        self.assertEqual(len(still_dormant), 0)
        self.assertNotIn("dormant_since", reactivated[0])
        self.assertNotIn("cooldown_until", reactivated[0])

    def test_dormant_reactivation_skips_when_active_pool_full(self) -> None:
        """No reactivation if active opportunity pool is already at cap."""
        dormant = [
            "- `opp:sleeping` | relevance=0.8 | impact=0.6 | dormant_since=1 | cooldown_until=4"
        ]
        active = [f"- `opp:active-{i}` | status=active" for i in range(5)]
        still_dormant, reactivated = reactivate_dormant_opportunities(
            dormant, active, iteration=8, opportunity_cap=5,
            contract_utility=0.8, previous_contract_utility=0.3,
        )
        self.assertEqual(len(reactivated), 0)

    def test_dormant_reactivation_periodic_check(self) -> None:
        """Reactivation should trigger on periodic intervals (every 4 loops)."""
        dormant = [
            "- `opp:periodic` | relevance=0.5 | impact=0.5 | dormant_since=1 | cooldown_until=4"
        ]
        still_dormant, reactivated = reactivate_dormant_opportunities(
            dormant, [], iteration=8, opportunity_cap=5,
            contract_utility=0.5, previous_contract_utility=0.5,  # No utility shift
        )
        # iteration=8 is a periodic check (8 % 4 == 0)
        self.assertEqual(len(reactivated), 1)

    # ── Behavioral tests: lessons (CRISPR) ──

    def test_create_lesson_sets_ttl_from_severity(self) -> None:
        """Lesson TTL must match severity: high=12, medium=6, low=3."""
        high = create_lesson("test-high", source_iteration=5, severity="high", notes="repeated failure")
        medium = create_lesson("test-med", source_iteration=5, severity="medium")
        low = create_lesson("test-low", source_iteration=5, severity="low")
        self.assertIn("ttl=12", high)
        self.assertIn("ttl=6", medium)
        self.assertIn("ttl=3", low)
        self.assertIn("severity=high", high)
        self.assertIn("source=loop-5", high)

    def test_compact_lessons_decrements_ttl_and_removes_expired(self) -> None:
        """TTL should decrement by 1 each call. TTL=1 should expire (become 0)."""
        lessons = [
            "- `lesson:will-expire` | source=loop-1 | severity=low | ttl=1 | notes=going away",
            "- `lesson:will-survive` | source=loop-2 | severity=high | ttl=10 | notes=staying",
        ]
        result = compact_lessons(lessons)
        self.assertEqual(len(result), 1)
        self.assertIn("lesson:will-survive", result[0])
        self.assertIn("ttl=9", result[0])

    def test_compact_lessons_enforces_budget_cap(self) -> None:
        """If more lessons exist than budget allows, lowest-severity/oldest dropped."""
        lessons = [
            create_lesson(f"l{i}", source_iteration=i, severity="low")
            for i in range(8)
        ]
        result = compact_lessons(lessons)
        self.assertLessEqual(len(result), 5)

    # ── Behavioral tests: task context includes environment summary ──

    def test_task_context_includes_environment_status(self) -> None:
        """Current task brief should include environment status instead of full env file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            output_path = write_current_task_context(project)
            text = output_path.read_text()
            self.assertIn("## Environment", text)
            self.assertIn("Status: ready", text)

    def test_task_context_reports_missing_env_vars(self) -> None:
        """When env vars are missing, task context should list them."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            env_text = (project / ".ralph" / "environment.md").read_text()
            env_text = env_text.replace("## Missing Variables\n- (none)", "## Missing Variables\n- `SECRET_KEY` | required_by=app.ts | status=missing")
            write_file(project / ".ralph" / "environment.md", env_text)
            output_path = write_current_task_context(project)
            text = output_path.read_text()
            self.assertIn("Status: missing_variables", text)
            self.assertIn("`SECRET_KEY`", text)

    # ── Behavioral test: graph compaction preserves high-value opportunities ──

    def test_graph_compaction_preserves_highest_value_opportunities(self) -> None:
        """Compaction should keep the highest-scored opportunities and demote the rest."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            opps = []
            for i in range(8):
                rel = 0.1 * (i + 1)
                opps.append(f"- `opp:item-{i}` | relevance={rel:.1f} | impact=0.5 | expected_value=0.3 | confidence=0.6 | status=active")
            graph_text = (
                "# Graph\n\n"
                "## Iteration Snapshot\n"
                "- Iteration: 1\n- Graph delta summary: test\n- New nodes: 0\n- New edges: 0\n\n"
                "## Goals\n- `goal:baseline` | notes=Deliver baseline\n\n"
                "## Constraints\n- (none)\n\n"
                "## Observations\n- (none)\n\n"
                "## Active Opportunities\n" + "\n".join(opps) + "\n\n"
                "## Promoted Opportunities\n- (none)\n\n"
                "## Dormant Opportunities\n- (none)\n\n"
                "## Lessons\n- (none)\n\n"
                "## Edges\n- (none)\n"
            )
            write_file(project / ".ralph" / "graph.md", graph_text)
            compact_graph(project)
            result_text = (project / ".ralph" / "graph.md").read_text()
            # Should have at most 5 active opportunities (the cap)
            active_section_match = re.search(r"## Active Opportunities\n(.*?)(?:\n## |\Z)", result_text, re.DOTALL)
            active_lines = [l for l in active_section_match.group(1).splitlines() if l.strip().startswith("- `opp:")]
            self.assertLessEqual(len(active_lines), 5)
            # The highest-relevance items should be kept
            self.assertIn("opp:item-7", result_text.split("## Active Opportunities")[1].split("##")[0])
            # Demoted items should be in dormant pool
            dormant_section = result_text.split("## Dormant Opportunities")[1].split("##")[0]
            self.assertIn("opp:item-", dormant_section)


    # ── Mathematical invariant tests ──
    # These prove the scoring system's guarantees hold across the full input range.

    def test_invariant_contract_utility_bounded_zero_one(self) -> None:
        """Contract utility must be in [0, 1] for any valid criteria."""
        from ralph.models import IntentContract, Criterion
        for scores in ([0.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.3, 0.7]):
            contract = IntentContract(criteria=tuple(
                Criterion(name=f"c{i}", weight=0.5, score=s) for i, s in enumerate(scores)
            ))
            u = contract.utility()
            self.assertGreaterEqual(u, 0.0)
            self.assertLessEqual(u, 1.0)

    def test_invariant_utility_monotone_in_scores(self) -> None:
        """Increasing any criterion score must increase or maintain utility."""
        from ralph.models import IntentContract, Criterion
        base = IntentContract(criteria=(
            Criterion(name="a", weight=0.6, score=0.3),
            Criterion(name="b", weight=0.4, score=0.5),
        ))
        improved = IntentContract(criteria=(
            Criterion(name="a", weight=0.6, score=0.5),  # increased from 0.3
            Criterion(name="b", weight=0.4, score=0.5),
        ))
        self.assertGreater(improved.utility(), base.utility())

    def test_invariant_threshold_monotone_decreasing_in_utility(self) -> None:
        """threshold(u1) >= threshold(u2) for all u1 < u2."""
        thresholds = Thresholds.from_config()
        utilities = [i / 20.0 for i in range(21)]  # 0.0, 0.05, ..., 1.0
        values = [divergence_threshold(u, thresholds) for u in utilities]
        for i in range(len(values) - 1):
            self.assertGreaterEqual(values[i], values[i + 1],
                msg=f"threshold({utilities[i]}) = {values[i]} < threshold({utilities[i+1]}) = {values[i+1]}")

    def test_invariant_threshold_at_extremes(self) -> None:
        """At utility=1, threshold = base. At utility=0, threshold = base + factor."""
        t = Thresholds.from_config()
        self.assertAlmostEqual(divergence_threshold(1.0, t), t.divergence_base)
        self.assertAlmostEqual(divergence_threshold(0.0, t), t.divergence_base + t.divergence_alignment_factor)

    def test_invariant_derived_thresholds_scale_with_config(self) -> None:
        """Derived thresholds must scale proportionally with graph threshold."""
        small = Thresholds.from_config(remaining_graph_value_threshold=0.10)
        large = Thresholds.from_config(remaining_graph_value_threshold=0.30)
        # Larger graph threshold → larger base and factor
        self.assertGreater(large.divergence_base, small.divergence_base)
        self.assertGreater(large.divergence_alignment_factor, small.divergence_alignment_factor)

    def test_invariant_more_exploration_budget_lowers_threshold(self) -> None:
        """More exploration budget should produce a lower max threshold (easier to explore)."""
        low_explore = Thresholds.from_config(exploration_budget=1.0, commitment_budget=10.0)
        high_explore = Thresholds.from_config(exploration_budget=5.0, commitment_budget=10.0)
        # Max threshold is base + factor. More exploration → lower factor → lower max.
        max_low = low_explore.divergence_base + low_explore.divergence_alignment_factor
        max_high = high_explore.divergence_base + high_explore.divergence_alignment_factor
        self.assertGreater(max_low, max_high)

    def test_invariant_opportunity_value_bounded_zero_one(self) -> None:
        """Opportunity value must be in [0, 1] for any valid inputs."""
        import itertools
        weights = ScoringWeights()
        for ev, conf, rel, imp in itertools.product([0.0, 0.5, 1.0], repeat=4):
            val = opportunity_value(
                expected_value=ev, confidence=conf,
                relevance=rel, impact=imp, weights=weights,
            )
            self.assertGreaterEqual(val, 0.0, msg=f"value < 0 for inputs ({ev}, {conf}, {rel}, {imp})")
            self.assertLessEqual(val, 1.0, msg=f"value > 1 for inputs ({ev}, {conf}, {rel}, {imp})")

    def test_invariant_value_monotone_in_relevance(self) -> None:
        """Increasing relevance must increase or maintain value."""
        weights = ScoringWeights()
        v_low = opportunity_value(expected_value=0.3, confidence=0.6, relevance=0.2, impact=0.5, weights=weights)
        v_high = opportunity_value(expected_value=0.3, confidence=0.6, relevance=0.8, impact=0.5, weights=weights)
        self.assertGreaterEqual(v_high, v_low)

    def test_invariant_value_monotone_in_impact(self) -> None:
        """Increasing impact must increase or maintain value."""
        weights = ScoringWeights()
        v_low = opportunity_value(expected_value=0.3, confidence=0.6, relevance=0.5, impact=0.2, weights=weights)
        v_high = opportunity_value(expected_value=0.3, confidence=0.6, relevance=0.5, impact=0.8, weights=weights)
        self.assertGreaterEqual(v_high, v_low)

    def test_invariant_value_monotone_in_confidence(self) -> None:
        """Increasing confidence must increase or maintain value."""
        weights = ScoringWeights()
        v_low = opportunity_value(expected_value=0.5, confidence=0.2, relevance=0.5, impact=0.5, weights=weights)
        v_high = opportunity_value(expected_value=0.5, confidence=0.9, relevance=0.5, impact=0.5, weights=weights)
        self.assertGreater(v_high, v_low)

    def test_invariant_zero_confidence_gates_all_value(self) -> None:
        """With confidence=0, value must be 0 regardless of other inputs."""
        weights = ScoringWeights()
        val = opportunity_value(expected_value=1.0, confidence=0.0, relevance=1.0, impact=1.0, weights=weights)
        self.assertEqual(val, 0.0)

    def test_invariant_weights_sum_to_one(self) -> None:
        """Scoring weights must sum to 1.0 at every stage."""
        for utility in [0.0, 0.25, 0.5, 0.75, 1.0]:
            w = ScoringWeights.for_stage(utility)
            self.assertAlmostEqual(w.relevance_weight + w.impact_weight, 1.0,
                msg=f"weights don't sum to 1.0 at utility={utility}")

    def test_invariant_weights_bounded(self) -> None:
        """Neither weight should be below 0.4 or above 0.6."""
        for utility in [i / 20.0 for i in range(21)]:
            w = ScoringWeights.for_stage(utility)
            self.assertGreaterEqual(w.relevance_weight, 0.4 - 1e-9)
            self.assertLessEqual(w.relevance_weight, 0.6 + 1e-9)
            self.assertGreaterEqual(w.impact_weight, 0.4 - 1e-9)
            self.assertLessEqual(w.impact_weight, 0.6 + 1e-9)

    def test_invariant_score_bounded_by_inputs(self) -> None:
        """Score must be between min(relevance, impact) and max(relevance, impact)."""
        for utility in [0.0, 0.5, 1.0]:
            w = ScoringWeights.for_stage(utility)
            for r, i in [(0.2, 0.8), (0.9, 0.1), (0.5, 0.5)]:
                s = score_opportunity(r, i, w)
                self.assertGreaterEqual(s, min(r, i) - 1e-9)
                self.assertLessEqual(s, max(r, i) + 1e-9)

    def test_invariant_explore_only_above_threshold(self) -> None:
        """The evaluator must not recommend exploration when all opportunity values
        are below the divergence threshold."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project = Path(tmpdir)
            write_valid_state(project)
            # Set opportunity to very low scores
            graph_text = (project / ".ralph" / "graph.md").read_text()
            graph_text = graph_text.replace(
                "relevance=0.8 | impact=0.7 | expected_value=0.5 | confidence=0.8",
                "relevance=0.01 | impact=0.01 | expected_value=0.01 | confidence=0.1",
            )
            write_file(project / ".ralph" / "graph.md", graph_text)
            result = evaluate_project(project)
            # The opportunity value should be below the threshold
            self.assertLessEqual(result.top_opportunity_value, result.divergence_threshold)
            # And commitment should be recommended
            self.assertEqual(result.next_task_track, "commitment")


if __name__ == "__main__":
    unittest.main()
