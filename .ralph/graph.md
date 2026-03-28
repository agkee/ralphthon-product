# Graph

## Iteration Snapshot
- Iteration: 20
- Graph delta summary: Stability loop 2 verified. 163 tests pass, build succeeds. No new opportunities. Environment false positives resolved in environment.md. Graph unchanged.; compacted to <= 20 nodes, <= 30 edges, <= 5 active opportunities
- New nodes: 0
- New edges: 0
## Goals
- `goal:invoke-loop` | notes=The P0 demo moment: shortcut → select → prompt → text at cursor in one unbroken motion. This is the Building Toward statement itself.
- `goal:context-quality` | notes=Interview extracts how the user thinks and communicates. Synthesis produces a context block that noticeably shapes generated output vs generic AI.
- `goal:context-creation-flow` | notes=Complete interview → synthesis → preview → save flow. The second demo moment — walk someone through creating a context.
- `goal:hackathon-demo-ready` | notes=Product is demo-ready for science-fair format. Quick Invoke live demo, contrast with ChatGPT, context creation walkthrough.
## Constraints
- `constraint:no-auth` | notes=Single-user, single-device, no authentication. All data local.
- `constraint:electron-only` | notes=Electron + React + TypeScript. No Tauri, no Swift, no web-only.
- `constraint:openai-only` | notes=OpenAI API only. gpt-5.4 for interview/synthesis, gpt-5.4-mini for generation.
- `constraint:no-e2e-tests` | notes=Vitest only. No E2E/Playwright/Cypress in V1.
## Observations
- `obs:interview-typography-over-bubbles` | notes=Interview designed with typography hierarchy instead of chat bubbles. AI questions rendered as text-lg font-medium, user answers as text-base with reduced opacity. This creates a guided-reflection feel rather than a messaging feel. reason=Building Toward Analysis says "the interview should breathe — generous spacing, room to think." Chat bubbles would have imported messaging-app mental models (quick replies, casual tone) — the opposite of the reflective state needed for extracting writing context.
- `obs:greenfield-repo` | notes=No code exists. The entire stack must be scaffolded from scratch — Electron, React, TypeScript, build pipeline, native module handling. This is the largest single risk to timeline.
- `obs:native-module-fragility` | notes=better-sqlite3 and keytar are native Node modules requiring electron-rebuild. The PRD explicitly warns about UNLOADABLE_DEPENDENCY errors if not externalized from Vite bundle. Build verification is a hard gate.
- `obs:text-injection-hardest-problem` | notes=FR-7 is the P0 technical challenge. AppleScript paste simulation is fragile across apps. Focus restoration has race conditions. Accessibility permission is required. The PRD marks this as P0 — Must Work. Failure here collapses the thesis.
- `obs:overlay-pre-creation-required` | notes=Building Toward Analysis: overlay must be pre-created and hidden, not instantiated on demand. Electron BrowserWindow creation takes 100-300ms — budget-busting for the 200ms target.
- `obs:context-preview-is-screenshot-moment` | notes=PRD explicitly calls the context preview card "the most designed moment in the app" and "the screenshot moment." This is the proof-of-quality artifact that makes users trust the system extracted something real.
- `obs:agent-prompt-is-ai-behavior-source` | notes=agent-prompt.md defines all AI system prompts, output contracts, and quality criteria. Implementation must load prompts from this file, not inline them.
- `obs:pnpm10-build-approval` | notes=pnpm 10 blocks native module build scripts by default. Must configure `pnpm.onlyBuiltDependencies` in package.json to allow better-sqlite3, keytar, electron, esbuild, @biomejs/biome to build. reason=Discovered during scaffold when electron-rebuild and native modules silently failed without approved builds. Connects to obs:native-module-fragility.
- `obs:summary` | notes=Merged lower-priority observations: obs:summary, obs:walkthrough-v1-complete
## Active Opportunities
- (none)
## Promoted Opportunities
- (none)
## Dormant Opportunities
- (none)
## Lessons
- (none)
## Edges
- (none)
## Retired Opportunities
- `opp:clipboard-preservation` | status=retired | notes=EXPLORED and INTEGRATED in iteration 14. clipboard-preserve.ts built with save/restore for text, HTML, RTF, image formats. 12 tests. Integrated into text-injection pipeline.
- `opp:context-memory-cache` | status=retired | notes=EXPLORED and INTEGRATED in iteration 16. context-cache.ts with populateCache/invalidateCache/getCachedContexts/getCachedContextById. Integrated into overlay IPC. Cache populated on app start, invalidated on all CRUD paths.
- `opp:zero-context-shortcut-handling` | status=retired | notes=Functional "No contexts yet" message sufficient. Impact too low for exploration.
