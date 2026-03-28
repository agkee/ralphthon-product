import fs from "node:fs";
import path from "node:path";
import OpenAI from "openai";
import type { InterviewMessage } from "./db/messages";

const MODEL = "gpt-4o";
const TIMEOUT_MS = 15_000;
const MAX_RETRIES = 1;

/**
 * Extract the Interview Agent system prompt from agent-prompt.md.
 * Everything between "# Interview Agent" and the next "---\n---" separator
 * (which divides Interview Agent from Quick Invoke Generator).
 */
let cachedSystemPrompt: string | null = null;

export function loadInterviewSystemPrompt(appRoot: string): string {
	if (cachedSystemPrompt) return cachedSystemPrompt;

	const promptPath = path.join(appRoot, "agent-prompt.md");
	const raw = fs.readFileSync(promptPath, "utf-8");

	// Extract everything from "# Interview Agent" up to the double-separator
	// that divides Interview Agent from Quick Invoke Generator
	const startMarker = "# Interview Agent";
	const endMarker = "\n---\n---\n";
	const startIdx = raw.indexOf(startMarker);
	const endIdx = raw.indexOf(endMarker, startIdx);

	if (startIdx === -1) {
		throw new Error("Could not find '# Interview Agent' in agent-prompt.md");
	}

	cachedSystemPrompt =
		endIdx === -1 ? raw.slice(startIdx) : raw.slice(startIdx, endIdx);

	return cachedSystemPrompt;
}

/** Reset cached prompt (for testing) */
export function resetPromptCache(): void {
	cachedSystemPrompt = null;
}

/**
 * Build the OpenAI messages array from interview history.
 * Follows the input format specified in agent-prompt.md:
 * System prompt, then alternating user/assistant messages.
 */
function buildChatMessages(
	systemPrompt: string,
	dbMessages: InterviewMessage[],
): Array<{ role: "system" | "user" | "assistant"; content: string }> {
	const messages: Array<{
		role: "system" | "user" | "assistant";
		content: string;
	}> = [{ role: "system", content: systemPrompt }];

	for (const msg of dbMessages) {
		if (msg.role === "user" || msg.role === "assistant") {
			messages.push({ role: msg.role, content: msg.content });
		}
	}

	return messages;
}

/**
 * Generate the next interview follow-up question.
 * Sends full conversation history to OpenAI and returns the AI's response.
 */
export async function generateNextQuestion(
	apiKey: string,
	systemPrompt: string,
	dbMessages: InterviewMessage[],
): Promise<string> {
	const client = new OpenAI({
		apiKey,
		timeout: TIMEOUT_MS,
		maxRetries: MAX_RETRIES,
	});

	const chatMessages = buildChatMessages(systemPrompt, dbMessages);

	const response = await client.chat.completions.create({
		model: MODEL,
		messages: chatMessages,
		temperature: 0.7,
		max_tokens: 300,
	});

	const content = response.choices[0]?.message?.content;
	if (!content) {
		throw new Error("Empty response from OpenAI interview agent");
	}

	return content.trim();
}
