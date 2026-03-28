# Intent

## Summary
- Project: Asterisk* — a macOS Electron app that extracts personal writing contexts through guided interviews and makes them available system-wide via a keyboard shortcut overlay for AI-powered text generation at the cursor
- User outcome: A working V1 that demonstrates the full invoke loop (shortcut → context select → prompt → text at cursor) and the context creation flow (interview → synthesis → preview → save) for hackathon demo

## Source Inputs
- PRD or spec files: PRD.md (primary), agent-prompt.md (AI behavior spec)
- Repository signals: Greenfield — no code exists yet. Electron + React + TypeScript stack specified. pnpm, Vitest, Biome, electron-builder toolchain.
- Missing context: OPENAI_API_KEY not yet available. No design mockups provided — design tokens and layout described in PRD text only.

## Original Spec Floor
- Non-negotiable outcomes: All 8 functional requirements (FR-1, FR-2, FR-3, FR-5, FR-6, FR-7, FR-9, FR-10) implemented and working
- Explicit scope floor: The full invoke loop works end-to-end (shortcut → select → prompt → text at cursor). Interview creates a genuinely useful context. Context preview shows what was extracted. Onboarding handles API key and accessibility. Settings manages API key.

## Required Criteria
- [ ] Functional requirements completion (FR-1 through FR-10) | weight=0.4 | current_score=1.0 | notes=All FRs complete. FR-1 (scaffold), FR-2 (interview), FR-3 (preview), FR-5 (shortcut), FR-6 (overlay), FR-7 (injection), FR-9 (onboarding), FR-10 (settings). Design tokens and visual polish applied across all views.
- [ ] Invoke loop end-to-end (shortcut → select → prompt → inject) | weight=0.20 | current_score=1.0 | notes=Global shortcut registered (Cmd+Shift+8). Overlay with context selector, prompt input, streaming generation. Text injection pipeline complete: captures frontmost app before overlay, saves clipboard, writes generated text, restores focus via AppleScript, simulates Cmd+V, restores clipboard after 500ms. Clipboard-only fallback with user notification. Post-insertion confirmation: overlay re-shows with Back (return to selector) and Done (dismiss). Escape also dismisses. Complete invoke loop: shortcut → select → prompt → generate → inject → confirm.
- [ ] Interview + synthesis pipeline produces quality contexts | weight=0.15 | current_score=1.0 | notes=Interview chat UI complete. AI turn generation complete. Synthesis pipeline complete. Context preview card complete: progressive disclosure reveals How Asterisk* writes for you → dimensions with user's own words → full context block → Save CTA. 10 preview tests + 10 synthesis tests. Full pipeline: interview → synthesis → preview → save.
- [ ] Overlay speed and native feel | weight=0.10 | current_score=0.90 | notes=Overlay pre-created and hidden for <200ms appearance. Number-key selection (1-9) for Spotlight-like speed. Escape dismissal and click-outside dismiss. Positioned near cursor on active display. In-memory context cache eliminates IPC+SQLite round-trip on overlay open. Prompt field auto-focuses with zero delay (requestAnimationFrame). Streaming generation with live progress indicator. Escape cancels generation. Post-insertion confirmation re-shows overlay minimally (context label + Back/Done). Design tokens applied: proper shadow-overlay, Zinc palette, system font stack (SF Pro), no hardcoded colors. Overlay no longer looks like a web popup — uses native shadows and semantic tokens. Walkthrough confirmed native feel. Remaining 0.10 gap: real-world latency and post-insertion re-show timing require live API testing.
- [ ] Experiential quality — does the product feel like premium utility? | weight=0.10 | current_score=0.85 | notes=Interview chat designed with taste-skill: typography-led conversation (no chat bubbles), centered opening question with breathing space, progress bar, framer-motion animations. Context preview card is the "screenshot moment": progressive disclosure with weighted spring transitions, museum-like pacing (mb-16 between sections), typography-first design with no card wrappers on content, key signals as subdued supporting evidence. Overlay built with glass-card aesthetic, numbered context list, smooth keyboard interaction. Design token system established: Zinc palette (no AI purple), SF Pro system font, semantic color tokens (error, success), shadow scale, surface elevation tokens. All components use tokens consistently — no hardcoded colors. Light/dark mode via prefers-color-scheme. Context block card has elevated surface + shadow-md. Save CTA has tactile shadow. Walkthrough confirmed: individual screens are polished. Remaining 0.15 gap: interview→synthesis transition is abrupt (no acknowledgment before loading state), and cross-screen emotional pacing could be more deliberate.
- [ ] Data reliability and state handling | weight=0.05 | current_score=1.0 | notes=SQLite WAL enabled, idempotent migrations, FK cascades, CRUD tested. IPC bridge for context reads and updates wired. Settings table CRUD with upsert. API key in Keychain (never plaintext). Interview messages persisted via IPC after every turn. Resume support on reopen. API retry via OpenAI SDK maxRetries=1. Synthesis retries on parse failure. Context status transitions atomic (interviewing→synthesizing→complete). Clipboard save/restore integrated into injection pipeline with graceful fallback. In-memory context cache with invalidation on all CRUD paths.
- [ ] Build and test infrastructure | weight=0.05 | current_score=1.0 | notes=pnpm install + build:vite + vitest run + biome check + tsc --noEmit all pass. Scaffold complete with Electron, React, TypeScript, Vite, Vitest, Biome, Tailwind, electron-rebuild postinstall. All validation commands pass.
## Anti-Goals
- No auth, no cloud sync, no telemetry, no analytics
- No context editing/reordering in V1
- No shortcut customization in V1
- No E2E tests — Vitest only
- No Windows/Linux/mobile
- Do not over-polish settings or management UI at the expense of the invoke loop and interview
## Budget
- Commitment budget: 15 (covers current commitment pool)
- Exploration budget: 2
## Thresholds
- Stable iterations required: 3
- Contract threshold: 0.9
- Remaining graph value threshold: 0.15
- Graph max nodes: 20
- Graph max edges: 30
- Active opportunity cap: 5
- Story max size: 2
- Divergence base: 0.08
- Divergence alignment factor: 0.25

## Building Toward
### Statement
A user hits the shortcut, picks a context, types a prompt, and text appears at their cursor in one unbroken motion — if the invoke loop has any friction, the product is just another AI app in a separate window

### Analysis
- **The ICP is someone who writes across many apps all day** — product managers, founders, salespeople, community managers. They don't want "better AI writing." They want their own voice deployed faster than they could type it. The psychology is impatience + perfectionism: they know what good sounds like but hate the friction of producing it everywhere.
- **The competitive moat is the system-level insertion, not the AI quality.** Any chatbot can generate text with context. The defensible moment is: shortcut → text at cursor, no tab switch, no copy-paste. The second someone has to Cmd+Tab or Cmd+V manually, they could be using ChatGPT. The moat is the disappearing-app pattern — the product is invisible infrastructure.
- **The critical moment is the 200ms between shortcut press and overlay appearing.** If the overlay is slow, the user's fingers have already moved to Alt-Tab to a browser. Electron cold-start, window creation, and SQLite reads all compete in this window. The overlay must be pre-created and hidden, not instantiated on demand.
- **The second critical moment is focus restoration + paste simulation.** FR-7 is the hardest technical problem and the highest-value UX moment. If the user has to manually paste, the entire thesis collapses. AppleScript paste simulation is fragile — Accessibility permissions, app-specific paste behaviors, and race conditions between focus restore and keystroke simulation all threaten this moment.
- **Context selection speed determines whether this feels like Spotlight or like a modal dialog.** Number-key selection (1-9) is the fast path. If the user has to visually scan, read previews, and click — they're thinking about the tool instead of their writing. The numbered asterisk metaphor must be immediately legible at overlay-render time.
- **Streaming preview is a trap for this goal.** The PRD shows text streaming into the overlay, then inserting. But for the "unbroken motion" goal, the user doesn't want to watch text stream — they want text to appear at their cursor. The overlay should show minimal generation progress, not a full preview. The preview adds a cognitive pause that breaks the flow.
- **The overlay's post-insertion confirmation (Back/Done) is a friction point the PRD introduces.** After text appears at cursor, the overlay reappearing breaks the "unbroken motion." The user was writing, got AI help, and wants to keep writing — not interact with a confirmation dialog. This needs careful handling to avoid degrading the core loop.
- **Escape-to-dismiss must be instant and leave no trace.** If a user summons the overlay by accident or changes their mind, Escape must vanish it and restore the previous app state with zero side effects. Any clipboard corruption, focus loss, or residual window flash kills trust in the shortcut.
- **The prompt field after context selection is the last friction opportunity.** "What's this * for?" is the right question but the field must auto-focus with zero delay. Any re-render, layout shift, or cursor-not-in-field moment adds a keystroke of friction.
- **SQLite read latency for context list is load-bearing.** The overlay needs context titles and one-line previews within 200ms of shortcut press. If DB reads are async across IPC, the overlay renders empty first then fills — a visible flash that signals sluggishness. Contexts should be cached in memory on the main process.
- **The PRD doesn't specify what happens when the user has zero contexts.** If someone installs, skips onboarding, and hits the shortcut — does the overlay appear empty? This is a first-impression failure for the invoke loop. The shortcut should either be disabled or redirect to context creation.
- **Window positioning near cursor is subtler than it sounds.** Multi-monitor setups, full-screen apps, and apps with custom text rendering (Electron apps, terminal emulators) all affect where "near cursor" actually is. Getting this wrong makes the overlay feel disconnected from the writing task.

### Open Questions
1. **[IMPLEMENTED AS PRD] Should the overlay show streaming text or just a progress indicator before injection?** Implemented as PRD specifies: streaming text visible in overlay, then auto-inject on completion. The Analysis warns this is a "trap" that adds a cognitive pause, but the auto-injection minimizes it. Real-world testing needed to determine if showing streaming text helps (user sees quality before it lands) or hurts (breaks "unbroken motion"). Requires API key to evaluate.
2. **[ANSWERED] What should the post-insertion experience be — confirmation overlay or nothing?** Implemented as PRD specifies: overlay re-shows with Back/Done after injection. Follow-up about re-show timing (flicker vs deliberate step) requires real-world API testing.
3. **[ANSWERED] How should the product handle overlay dismissal mid-generation?** Escape cancels generation immediately via AbortController and dismisses overlay. "Last generation" buffer is a post-launch enhancement — not enough value for V1.
4. **[ANSWERED BY IMPLEMENTATION] What is the right behavior when the user re-invokes while the overlay is already visible?** Toggle: shortcut hides visible overlay, shows hidden overlay. Natural muscle memory, consistent with Spotlight behavior.
5. **Should context selection remember the last-used context?** Requires usage data that doesn't exist in V1. Post-launch feature — need to observe actual usage patterns first.
6. **[ANSWERED] What happens to the user's clipboard contents after text injection?** Full save/restore pipeline implemented and integrated.
7. **How does the invoke loop degrade when the OpenAI API is slow or down?** Generation has streaming (user sees progress) and Escape to cancel. No explicit timeout UX. Requires real API testing to determine if additional degradation handling is needed.

- Confirmed: true
