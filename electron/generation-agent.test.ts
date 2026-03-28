// @vitest-environment node
import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
	buildGenerationUserMessage,
	generateText,
	loadGenerationSystemPrompt,
	resetGenerationPromptCache,
} from "./generation-agent";

// Mock OpenAI with streaming support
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

/** Helper to create an async iterable that yields chunks */
function makeStream(
	chunks: string[],
): AsyncIterable<{ choices: Array<{ delta: { content: string | null } }> }> {
	return {
		async *[Symbol.asyncIterator]() {
			for (const chunk of chunks) {
				yield { choices: [{ delta: { content: chunk } }] };
			}
		},
	};
}

describe("generation-agent", () => {
	beforeEach(() => {
		mockCreate.mockReset();
		resetGenerationPromptCache();
	});

	afterEach(() => {
		resetGenerationPromptCache();
	});

	describe("loadGenerationSystemPrompt", () => {
		it("extracts Quick Invoke Generator system prompt from agent-prompt.md", () => {
			const appRoot = path.resolve(__dirname, "..");
			const prompt = loadGenerationSystemPrompt(appRoot);

			expect(prompt).toContain("You are a writing assistant for Asterisk");
			expect(prompt).toContain("Output ONLY the text to be inserted");
			expect(prompt).not.toContain("# Interview Agent");
		});

		it("caches the prompt on subsequent calls", () => {
			const appRoot = path.resolve(__dirname, "..");
			const readSpy = vi.spyOn(fs, "readFileSync");

			loadGenerationSystemPrompt(appRoot);
			loadGenerationSystemPrompt(appRoot);

			expect(readSpy).toHaveBeenCalledTimes(1);
			readSpy.mockRestore();
		});

		it("throws when agent-prompt.md is missing the Quick Invoke section", () => {
			const tmpDir = fs.mkdtempSync("/tmp/gen-agent-test-");
			fs.writeFileSync(
				path.join(tmpDir, "agent-prompt.md"),
				"# No quick invoke section here",
			);

			expect(() => loadGenerationSystemPrompt(tmpDir)).toThrow(
				"Could not find '# Quick Invoke Generator'",
			);

			fs.rmSync(tmpDir, { recursive: true });
		});
	});

	describe("buildGenerationUserMessage", () => {
		it("formats context and prompt according to agent-prompt.md spec", () => {
			const msg = buildGenerationUserMessage(
				1,
				"Startup Voice",
				"You are a founder leading an AI company...",
				"Write a cold email to a VC",
			);

			expect(msg).toBe(
				"Primary context (*1 — Startup Voice):\nYou are a founder leading an AI company...\n\nUser request:\nWrite a cold email to a VC",
			);
		});
	});

	describe("generateText", () => {
		it("streams chunks via onChunk callback and returns full text", async () => {
			mockCreate.mockResolvedValue(makeStream(["Hello", " there", "!"]));

			const chunks: string[] = [];
			const result = await generateText(
				"sk-test",
				"system prompt",
				"user message",
				(chunk) => chunks.push(chunk),
			);

			expect(chunks).toEqual(["Hello", " there", "!"]);
			expect(result).toBe("Hello there!");
		});

		it("calls OpenAI with streaming enabled and correct model", async () => {
			mockCreate.mockResolvedValue(makeStream(["text"]));

			await generateText("sk-test", "sys", "usr", vi.fn());

			expect(mockCreate).toHaveBeenCalledTimes(1);
			const [args, opts] = mockCreate.mock.calls[0];
			expect(args.model).toBe("gpt-4o-mini");
			expect(args.stream).toBe(true);
			expect(args.messages[0]).toEqual({ role: "system", content: "sys" });
			expect(args.messages[1]).toEqual({ role: "user", content: "usr" });
		});

		it("throws on empty response", async () => {
			mockCreate.mockResolvedValue(makeStream([]));

			await expect(
				generateText("sk-test", "sys", "usr", vi.fn()),
			).rejects.toThrow("Empty response from OpenAI generation agent");
		});

		it("skips null delta content chunks", async () => {
			const stream = {
				async *[Symbol.asyncIterator]() {
					yield { choices: [{ delta: { content: null } }] };
					yield { choices: [{ delta: { content: "text" } }] };
				},
			};
			mockCreate.mockResolvedValue(stream);

			const chunks: string[] = [];
			const result = await generateText("sk-test", "sys", "usr", (c) =>
				chunks.push(c),
			);

			expect(chunks).toEqual(["text"]);
			expect(result).toBe("text");
		});

		it("passes abort signal to OpenAI client", async () => {
			mockCreate.mockResolvedValue(makeStream(["ok"]));
			const controller = new AbortController();

			await generateText(
				"sk-test",
				"sys",
				"usr",
				vi.fn(),
				controller.signal,
			);

			const opts = mockCreate.mock.calls[0][1];
			expect(opts.signal).toBe(controller.signal);
		});
	});
});
