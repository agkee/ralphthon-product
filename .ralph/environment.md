# Environment

## Sources
- Loaded env files: (none)
- Inventory generated from: ralphthon-prism/tests/test_harness.py
- Generated at: 2026-03-28T14:34:06-07:00
- Secret values stored in Ralph state: no

## Available Variables
- (none)

## Inferred Required Variables
- `OPENAI_API_KEY` | required_by=ralphthon-prism/tests/test_harness.py | status=not_required_for_build | notes=Runtime dependency entered by user during onboarding (FR-9). Not needed for build or test verification. All tests use mocked API responses.
- `STRIPE_SECRET_KEY` | required_by=ralphthon-prism/tests/test_harness.py | status=false_positive | notes=No Stripe/payment functionality in the PRD or codebase. False positive from test harness inventory.
- (none)

## Missing Variables
- (none)

## Notes
- Use `.env.ralph` for project secrets Ralph should load during init and execution.
- Do not copy secret values into `.ralph/` files; record variable names and readiness only.
- If a required variable is missing, Ralph should treat it as missing context and reflect that in intent, plan, graph, or run-state notes.
- If a required variable is missing, Ralph should treat it as missing context and plan accordingly.
