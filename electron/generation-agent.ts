import fs from "node:fs";
import path from "node:path";
import OpenAI from "openai";

const MODEL = "gpt-4o-mini";
const TIMEOUT_MS = 15_000;
const MAX_RETRIES = 1;

/**
 * Extract the Quick Invoke Generator system prompt from agent-prompt.md.
 * The system prompt lives inside a fenced code block under "## System Prompt"
 * in the "# Quick Invoke Generator" section.
 */
let cachedSystemPrompt: string | null = null;

export function loadGenerationSystemPrompt(appRoot: string): string {
	if (cachedSystemPrompt) return cachedSystemPrompt;

	const promptPath = path.join(appRoot, "agent-prompt.md");
	const raw = fs.readFileSync(promptPath, "utf-8");

	const sectionMarker = "# Quick Invoke Generator";
	const sectionIdx = raw.indexOf(sectionMarker);
	if (sectionIdx === -1) {
		throw new Error(
			"Could not find '# Quick Invoke Generator' in agent-prompt.md",
		);
	}

	// Extract the fenced code block under "## System Prompt"
	const section = raw.slice(sectionIdx);
	const codeStart = section.indexOf("```\n", section.indexOf("## System Prompt"));
	const codeEnd = section.indexOf("\n```", codeStart + 4);

	if (codeStart === -1 || codeEnd === -1) {
		throw new Error(
			"Could not find system prompt code block in Quick Invoke Generator section",
		);
	}

	cachedSystemPrompt = section.slice(codeStart + 4, codeEnd).trim();
	return cachedSystemPrompt;
}

/** Reset cached prompt (for testing) */
export function resetGenerationPromptCache(): void {
	cachedSystemPrompt = null;
}

/**
 * Build the user message for Quick Invoke generation.
 * Follows the input format from agent-prompt.md.
 */
export function buildGenerationUserMessage(
	contextNumber: number,
	contextTitle: string,
	fullContextBlock: string,
	userPrompt: string,
): string {
	return `Primary context (*${contextNumber} — ${contextTitle}):\n${fullContextBlock}\n\nUser request:\n${userPrompt}`;
}

/**
 * Generate text using the Quick Invoke Generator.
 * Streams chunks via the onChunk callback for progressive display.
 * Returns the full generated text.
 */
export async function generateText(
	apiKey: string,
	systemPrompt: string,
	userMessage: string,
	onChunk: (chunk: string) => void,
	signal?: AbortSignal,
): Promise<string> {
	const client = new OpenAI({
		apiKey,
		timeout: TIMEOUT_MS,
		maxRetries: MAX_RETRIES,
	});

	const stream = await client.chat.completions.create(
		{
			model: MODEL,
			messages: [
				{ role: "system", content: systemPrompt },
				{ role: "user", content: userMessage },
			],
			temperature: 0.7,
			max_tokens: 1000,
			stream: true,
		},
		{ signal },
	);

	let fullText = "";

	for await (const chunk of stream) {
		const delta = chunk.choices[0]?.delta?.content;
		if (delta) {
			fullText += delta;
			onChunk(delta);
		}
	}

	if (!fullText) {
		throw new Error("Empty response from OpenAI generation agent");
	}

	return fullText;
}
