// @vitest-environment node
import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { InterviewMessage } from "./db/messages";
import {
	generateNextQuestion,
	loadInterviewSystemPrompt,
	resetPromptCache,
} from "./interview-agent";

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

describe("interview-agent", () => {
	beforeEach(() => {
		mockCreate.mockReset();
		resetPromptCache();
	});

	afterEach(() => {
		resetPromptCache();
	});

	describe("loadInterviewSystemPrompt", () => {
		it("extracts interview agent section from agent-prompt.md", () => {
			const appRoot = path.resolve(__dirname, "..");
			const prompt = loadInterviewSystemPrompt(appRoot);

			expect(prompt).toContain("# Interview Agent");
			expect(prompt).toContain("You are the interview agent for Asterisk");
			expect(prompt).toContain("Non-Negotiables");
			expect(prompt).not.toContain("# Quick Invoke Generator");
		});

		it("caches the prompt on subsequent calls", () => {
			const appRoot = path.resolve(__dirname, "..");
			const readSpy = vi.spyOn(fs, "readFileSync");

			loadInterviewSystemPrompt(appRoot);
			loadInterviewSystemPrompt(appRoot);

			expect(readSpy).toHaveBeenCalledTimes(1);
			readSpy.mockRestore();
		});

		it("throws when agent-prompt.md is missing the marker", () => {
			const tmpDir = fs.mkdtempSync("/tmp/interview-agent-test-");
			fs.writeFileSync(
				path.join(tmpDir, "agent-prompt.md"),
				"# No interview section here",
			);

			expect(() => loadInterviewSystemPrompt(tmpDir)).toThrow(
				"Could not find '# Interview Agent'",
			);

			fs.rmSync(tmpDir, { recursive: true });
		});
	});

	describe("generateNextQuestion", () => {
		const fakeMessages: InterviewMessage[] = [
			{
				id: 1,
				context_id: 1,
				role: "user",
				content: "I'm building an AI coding agent",
				step_index: 0,
				created_at: "2026-01-01T00:00:00Z",
			},
		];

		it("sends full conversation history to OpenAI and returns response", async () => {
			mockCreate.mockResolvedValue({
				choices: [
					{
						message: {
							content:
								"When you say 'coding agent' — is this replacing a workflow you personally hate?",
						},
					},
				],
			});

			const result = await generateNextQuestion(
				"sk-test-key",
				"You are the interview agent...",
				fakeMessages,
			);

			expect(result).toBe(
				"When you say 'coding agent' — is this replacing a workflow you personally hate?",
			);

			expect(mockCreate).toHaveBeenCalledTimes(1);
			const callArgs = mockCreate.mock.calls[0][0];
			expect(callArgs.messages).toHaveLength(2);
			expect(callArgs.messages[0].role).toBe("system");
			expect(callArgs.messages[1]).toEqual({
				role: "user",
				content: "I'm building an AI coding agent",
			});
		});

		it("builds alternating user/assistant messages correctly", async () => {
			const fullConversation: InterviewMessage[] = [
				{
					id: 1,
					context_id: 1,
					role: "user",
					content: "Building an AI tool",
					step_index: 0,
					created_at: "",
				},
				{
					id: 2,
					context_id: 1,
					role: "assistant",
					content: "What problem does it solve?",
					step_index: 1,
					created_at: "",
				},
				{
					id: 3,
					context_id: 1,
					role: "user",
					content: "Junior devs waste time on boilerplate",
					step_index: 2,
					created_at: "",
				},
			];

			mockCreate.mockResolvedValue({
				choices: [{ message: { content: "Follow-up question" } }],
			});

			await generateNextQuestion(
				"sk-test-key",
				"System prompt",
				fullConversation,
			);

			const callArgs = mockCreate.mock.calls[0][0];
			expect(callArgs.messages).toHaveLength(4);
			expect(callArgs.messages[0].role).toBe("system");
			expect(callArgs.messages[1].role).toBe("user");
			expect(callArgs.messages[2].role).toBe("assistant");
			expect(callArgs.messages[3].role).toBe("user");
		});

		it("throws on empty response from OpenAI", async () => {
			mockCreate.mockResolvedValue({
				choices: [{ message: { content: null } }],
			});

			await expect(
				generateNextQuestion("sk-test-key", "prompt", fakeMessages),
			).rejects.toThrow("Empty response from OpenAI interview agent");
		});

		it("skips system role messages from DB", async () => {
			const messagesWithSystem: InterviewMessage[] = [
				{
					id: 1,
					context_id: 1,
					role: "system",
					content: "internal note",
					step_index: 0,
					created_at: "",
				},
				{
					id: 2,
					context_id: 1,
					role: "user",
					content: "My answer",
					step_index: 0,
					created_at: "",
				},
			];

			mockCreate.mockResolvedValue({
				choices: [{ message: { content: "Question" } }],
			});

			await generateNextQuestion(
				"sk-test-key",
				"System prompt",
				messagesWithSystem,
			);

			const callArgs = mockCreate.mock.calls[0][0];
			expect(callArgs.messages).toHaveLength(2);
			expect(callArgs.messages[0].role).toBe("system");
			expect(callArgs.messages[1].role).toBe("user");
		});

		it("configures OpenAI client with timeout and retries", async () => {
			mockCreate.mockResolvedValue({
				choices: [{ message: { content: "Q" } }],
			});

			await generateNextQuestion("sk-test-key", "prompt", fakeMessages);

			const OpenAI = vi.mocked((await import("openai")).default);
			expect(OpenAI).toHaveBeenCalledWith({
				apiKey: "sk-test-key",
				timeout: 15_000,
				maxRetries: 1,
			});
		});
	});
});
