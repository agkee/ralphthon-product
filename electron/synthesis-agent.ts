import OpenAI from "openai";
import type { InterviewMessage } from "./db/messages";
import { loadInterviewSystemPrompt } from "./interview-agent";

const MODEL = "gpt-4o";
const TIMEOUT_MS = 120_000;
const MAX_RETRIES = 2;

export interface SynthesisResult {
	title: string;
	how_asterisk_writes_for_you: string;
	summary: string;
	full_context_block: string;
	dimensions_json: string;
	key_signals_json: string;
}

/**
 * Parse the markdown synthesis output from the Interview Agent into structured fields.
 * The agent produces sections marked with ### headers after the 5th follow-up answer.
 */
export function parseSynthesisMarkdown(markdown: string): SynthesisResult {
	const sections = splitMarkdownSections(markdown);

	const title = extractTitle(sections);
	const how_asterisk_writes_for_you = extractSection(sections, [
		"how asterisk* writes for you",
		"how asterisk writes for you",
	]);
	const summary = extractSection(sections, ["context summary", "summary"]);
	const full_context_block = extractSection(sections, [
		"full context block",
		"context block",
	]);
	const dimensions = extractSection(sections, [
		"context dimensions",
		"dimensions",
	]);
	const keySignals = extractSection(sections, ["key signals", "signals"]);

	if (!title) {
		throw new SynthesisParseError("Missing context title in synthesis output");
	}
	if (!full_context_block) {
		throw new SynthesisParseError(
			"Missing full context block in synthesis output",
		);
	}

	return {
		title,
		how_asterisk_writes_for_you: how_asterisk_writes_for_you || "",
		summary: summary || "",
		full_context_block,
		dimensions_json: JSON.stringify({ text: dimensions || "" }),
		key_signals_json: JSON.stringify({ text: keySignals || "" }),
	};
}

export class SynthesisParseError extends Error {
	constructor(message: string) {
		super(message);
		this.name = "SynthesisParseError";
	}
}

/**
 * Split markdown into sections. Returns array of [originalHeader, lowercaseHeader, content].
 */
function splitMarkdownSections(
	markdown: string,
): Array<{ original: string; lower: string; content: string }> {
	const result: Array<{ original: string; lower: string; content: string }> =
		[];
	const headerRegex = /^###\s+(.+)$/gm;
	const matches: Array<{ header: string; index: number; end: number }> = [];

	for (
		let match = headerRegex.exec(markdown);
		match !== null;
		match = headerRegex.exec(markdown)
	) {
		matches.push({
			header: match[1].trim(),
			index: match.index + match[0].length,
			end: match.index,
		});
	}

	for (let i = 0; i < matches.length; i++) {
		const start = matches[i].index;
		const end = i + 1 < matches.length ? matches[i + 1].end : markdown.length;
		const content = markdown.slice(start, end).trim();
		result.push({
			original: matches[i].header,
			lower: matches[i].header.toLowerCase(),
			content,
		});
	}

	return result;
}

type SectionList = Array<{ original: string; lower: string; content: string }>;

/**
 * Extract the context title from the synthesis.
 * Expected format: ### *{number} — TITLE or ### TITLE
 */
function extractTitle(sections: SectionList): string | null {
	for (const { original } of sections) {
		// Match patterns like "*1 — Founder · AI Infrastructure"
		const dashMatch = original.match(/[—–-]\s*(.+)/);
		if (dashMatch) {
			return dashMatch[1].trim();
		}
	}
	// Fallback: first section header that isn't a known section
	const knownHeaders = [
		"how asterisk* writes for you",
		"how asterisk writes for you",
		"context summary",
		"summary",
		"full context block",
		"context block",
		"context dimensions",
		"dimensions",
		"key signals",
		"signals",
		"confidence notes",
	];
	for (const { original, lower } of sections) {
		if (!knownHeaders.includes(lower)) {
			return original;
		}
	}
	return null;
}

/**
 * Extract a section by trying multiple possible header names.
 */
function extractSection(
	sections: SectionList,
	candidates: string[],
): string | null {
	for (const candidate of candidates) {
		for (const { lower, content } of sections) {
			if (lower.includes(candidate)) {
				return content;
			}
		}
	}
	return null;
}

/**
 * Run synthesis: send the full interview transcript to OpenAI and parse the result.
 * The Interview Agent system prompt instructs the model to produce synthesis
 * after receiving all 6 user answers (opening + 5 follow-ups).
 */
export async function runSynthesis(
	apiKey: string,
	appRoot: string,
	dbMessages: InterviewMessage[],
): Promise<SynthesisResult> {
	const systemPrompt = loadInterviewSystemPrompt(appRoot);

	const client = new OpenAI({
		apiKey,
		timeout: TIMEOUT_MS,
		maxRetries: MAX_RETRIES,
	});

	const messages: Array<{
		role: "system" | "user" | "assistant";
		content: string;
	}> = [{ role: "system", content: systemPrompt }];

	for (const msg of dbMessages) {
		if (msg.role === "user" || msg.role === "assistant") {
			messages.push({ role: msg.role, content: msg.content });
		}
	}

	const response = await client.chat.completions.create({
		model: MODEL,
		messages,
		temperature: 0.7,
		max_tokens: 2000,
	});

	const content = response.choices[0]?.message?.content;
	if (!content) {
		throw new Error("Empty response from OpenAI synthesis");
	}

	try {
		return parseSynthesisMarkdown(content);
	} catch (e) {
		if (e instanceof SynthesisParseError) {
			// Retry once on parse failure per acceptance criteria
			const retryResponse = await client.chat.completions.create({
				model: MODEL,
				messages,
				temperature: 0.7,
				max_tokens: 2000,
			});

			const retryContent = retryResponse.choices[0]?.message?.content;
			if (!retryContent) {
				throw new Error("Empty response from OpenAI synthesis retry");
			}
			return parseSynthesisMarkdown(retryContent);
		}
		throw e;
	}
}
