// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { InterviewMessage } from "./db/messages";
import {
	SynthesisParseError,
	parseSynthesisMarkdown,
	runSynthesis,
} from "./synthesis-agent";

const mockCreate = vi.fn();

vi.mock("openai", () => {
	return {
		default: vi.fn().mockImplementation(() => ({
			chat: {
				completions: {
					create: mockCreate,
				},
			},
		})),
	};
});

vi.mock("./interview-agent", () => ({
	loadInterviewSystemPrompt: vi
		.fn()
		.mockReturnValue("System prompt for interview agent"),
}));

const VALID_SYNTHESIS = `
### *1 — Founder · AI Infrastructure

### How Asterisk* Writes for You

You talk about your founder journey in terms of the people you're trying to reach, but when you described the onboarding redesign, you spent two minutes on a micro-interaction. Your writing should lead with people but get specific about craft.

### Context Summary

A founder building AI infrastructure who leads with pattern recognition. Frames problems through the lens of developer experience rather than business metrics. Communicates with compression — says in 10 words what others say in 50.

### Context Dimensions

**How they frame ideas:** Leads with the problem, not the solution. Every explanation starts with what's broken before proposing what to build.

**Communication style:** Direct and compressed. Prefers concrete examples over abstract principles.

### Full Context Block

You are a technical founder building AI infrastructure tools. Your orientation is developer-first — you think about problems through the lens of the person using your tool, not the person buying it.

You frame ideas by leading with the broken workflow, then proposing the fix. You compress naturally — your instinct is to say less, not more. When you expand, it's because the detail matters, not because you're filling space.

Your tone is direct, warm when it matters, and allergic to corporate language. You use specific observations over general claims.

Get right: the compression. Never pad. Lead with problems. Use "you" not "we" in external communication.

### Key Signals

- **Pattern:** Every explanation started with the problem, never the solution
- **Contrast:** Claims brevity but stories about people are detailed and layered
- **Priority:** Developer experience over business metrics, consistently
- **Voice:** Compression — 10 words where others use 50
- **Gap:** Never mentioned competition or market positioning

### Confidence Notes

Strong signal on communication style and framing patterns. Thinner on voice in formal writing contexts — only one data point from the pitch description.
`;

describe("parseSynthesisMarkdown", () => {
	it("parses valid synthesis output into structured fields", () => {
		const result = parseSynthesisMarkdown(VALID_SYNTHESIS);

		expect(result.title).toBe("Founder · AI Infrastructure");
		expect(result.how_asterisk_writes_for_you).toContain(
			"Your writing should lead with people but get specific about craft",
		);
		expect(result.summary).toContain("pattern recognition");
		expect(result.full_context_block).toContain(
			"You are a technical founder building AI infrastructure tools",
		);
		expect(result.dimensions_json).toBeTruthy();
		expect(result.key_signals_json).toBeTruthy();

		const dimensions = JSON.parse(result.dimensions_json);
		expect(dimensions.text).toContain("How they frame ideas");

		const signals = JSON.parse(result.key_signals_json);
		expect(signals.text).toContain("Pattern:");
	});

	it("throws SynthesisParseError when title is missing", () => {
		const noTitle = `
### How Asterisk* Writes for You

Some content here.

### Full Context Block

Some context block content here.
`;
		expect(() => parseSynthesisMarkdown(noTitle)).toThrow(SynthesisParseError);
		expect(() => parseSynthesisMarkdown(noTitle)).toThrow(
			"Missing context title",
		);
	});

	it("throws SynthesisParseError when full context block is missing", () => {
		const noBlock = `
### *1 — Test Title

### How Asterisk* Writes for You

Some content.

### Context Summary

A summary.
`;
		expect(() => parseSynthesisMarkdown(noBlock)).toThrow(SynthesisParseError);
		expect(() => parseSynthesisMarkdown(noBlock)).toThrow(
			"Missing full context block",
		);
	});

	it("handles minimal valid output", () => {
		const minimal = `
### *2 — Minimal Context

### Full Context Block

You are a person who writes things. Your voice is distinct.
`;
		const result = parseSynthesisMarkdown(minimal);
		expect(result.title).toBe("Minimal Context");
		expect(result.full_context_block).toContain(
			"You are a person who writes things",
		);
		expect(result.how_asterisk_writes_for_you).toBe("");
		expect(result.summary).toBe("");
	});

	it("handles em-dash and en-dash in title", () => {
		const emDash = `
### *3 – Traveler · Authentic Local

### Full Context Block

Context block content.
`;
		const result = parseSynthesisMarkdown(emDash);
		expect(result.title).toBe("Traveler · Authentic Local");
	});
});

describe("runSynthesis", () => {
	const fakeMessages: InterviewMessage[] = [
		{
			id: 1,
			context_id: 1,
			role: "user",
			content: "I build AI tools",
			step_index: 0,
			created_at: "",
		},
		{
			id: 2,
			context_id: 1,
			role: "assistant",
			content: "What problem?",
			step_index: 1,
			created_at: "",
		},
		{
			id: 3,
			context_id: 1,
			role: "user",
			content: "Boilerplate",
			step_index: 2,
			created_at: "",
		},
		{
			id: 4,
			context_id: 1,
			role: "assistant",
			content: "Who struggles?",
			step_index: 3,
			created_at: "",
		},
		{
			id: 5,
			context_id: 1,
			role: "user",
			content: "Junior devs",
			step_index: 4,
			created_at: "",
		},
		{
			id: 6,
			context_id: 1,
			role: "assistant",
			content: "Pattern?",
			step_index: 5,
			created_at: "",
		},
		{
			id: 7,
			context_id: 1,
			role: "user",
			content: "Seniors too",
			step_index: 6,
			created_at: "",
		},
		{
			id: 8,
			context_id: 1,
			role: "assistant",
			content: "How do you talk about it?",
			step_index: 7,
			created_at: "",
		},
		{
			id: 9,
			context_id: 1,
			role: "user",
			content: "Lead with the problem",
			step_index: 8,
			created_at: "",
		},
		{
			id: 10,
			context_id: 1,
			role: "assistant",
			content: "Writing voice?",
			step_index: 9,
			created_at: "",
		},
		{
			id: 11,
			context_id: 1,
			role: "user",
			content: "Direct and compressed",
			step_index: 10,
			created_at: "",
		},
	];

	beforeEach(() => {
		mockCreate.mockReset();
	});

	it("sends full conversation history and returns parsed synthesis", async () => {
		mockCreate.mockResolvedValue({
			choices: [{ message: { content: VALID_SYNTHESIS } }],
		});

		const result = await runSynthesis("sk-test", "/fake/root", fakeMessages);

		expect(result.title).toBe("Founder · AI Infrastructure");
		expect(result.full_context_block).toContain("technical founder");

		const callArgs = mockCreate.mock.calls[0][0];
		// System + 11 user/assistant messages
		expect(callArgs.messages).toHaveLength(12);
		expect(callArgs.messages[0].role).toBe("system");
		expect(callArgs.model).toBe("gpt-4o");
		expect(callArgs.max_tokens).toBe(2000);
	});

	it("configures OpenAI client with 30s timeout", async () => {
		mockCreate.mockResolvedValue({
			choices: [{ message: { content: VALID_SYNTHESIS } }],
		});

		await runSynthesis("sk-test", "/fake/root", fakeMessages);

		const OpenAI = vi.mocked((await import("openai")).default);
		expect(OpenAI).toHaveBeenCalledWith({
			apiKey: "sk-test",
			timeout: 30_000,
			maxRetries: 1,
		});
	});

	it("retries once on parse failure", async () => {
		// First call returns unparseable output, second returns valid
		mockCreate
			.mockResolvedValueOnce({
				choices: [
					{
						message: {
							content: "Just some random text with no markdown sections",
						},
					},
				],
			})
			.mockResolvedValueOnce({
				choices: [{ message: { content: VALID_SYNTHESIS } }],
			});

		const result = await runSynthesis("sk-test", "/fake/root", fakeMessages);

		expect(mockCreate).toHaveBeenCalledTimes(2);
		expect(result.title).toBe("Founder · AI Infrastructure");
	});

	it("throws on empty response", async () => {
		mockCreate.mockResolvedValue({
			choices: [{ message: { content: null } }],
		});

		await expect(
			runSynthesis("sk-test", "/fake/root", fakeMessages),
		).rejects.toThrow("Empty response from OpenAI synthesis");
	});

	it("throws if both attempts fail parsing", async () => {
		mockCreate.mockResolvedValue({
			choices: [{ message: { content: "No valid sections here" } }],
		});

		await expect(
			runSynthesis("sk-test", "/fake/root", fakeMessages),
		).rejects.toThrow(SynthesisParseError);
	});
});
