/// <reference types="vite/client" />

// AsteriskAPI is defined in electron/preload.ts but we declare the
// renderer-visible shape here to avoid importing Node/Electron types
// into the Vite-bundled renderer code.
interface AsteriskRendererAPI {
	overlay: {
		show(): Promise<void>;
		hide(): Promise<void>;
		onOpened(callback: () => void): () => void;
		generate(contextId: number, prompt: string): Promise<string | null>;
		cancelGeneration(): Promise<void>;
		onGenerateChunk(callback: (chunk: string) => void): () => void;
		onGenerateDone(callback: () => void): () => void;
		onGenerateError(callback: (error: string) => void): () => void;
		injectText(
			text: string,
		): Promise<{ success: boolean; method: string; error?: string }>;
		onInjectResult(
			callback: (result: {
				success: boolean;
				method: string;
				error?: string;
			}) => void,
		): () => void;
	};
	contexts: {
		getAll(): Promise<
			Array<{
				id: number;
				number: number;
				title: string;
				summary: string;
				status: "interviewing" | "synthesizing" | "complete";
				how_asterisk_writes_for_you: string | null;
				full_context_block: string;
				dimensions_json: string | null;
				key_signals_json: string | null;
				created_at: string;
				updated_at: string;
			}>
		>;
		getById(id: number): Promise<
			| {
					id: number;
					number: number;
					title: string;
					summary: string;
					status: "interviewing" | "synthesizing" | "complete";
					how_asterisk_writes_for_you: string | null;
					full_context_block: string;
					dimensions_json: string | null;
					key_signals_json: string | null;
					created_at: string;
					updated_at: string;
			  }
			| undefined
		>;
		create(): Promise<{
			id: number;
			number: number;
			title: string;
			summary: string;
			status: "interviewing" | "synthesizing" | "complete";
		}>;
		delete(id: number): Promise<boolean>;
		update(
			id: number,
			updates: Record<string, unknown>,
		): Promise<{
			id: number;
			number: number;
			title: string;
			summary: string;
			status: "interviewing" | "synthesizing" | "complete";
			how_asterisk_writes_for_you: string | null;
			full_context_block: string;
			dimensions_json: string | null;
			key_signals_json: string | null;
			created_at: string;
			updated_at: string;
		}>;
	};
	interview: {
		getMessages(
			contextId: number,
		): Promise<
			Array<{ role: "user" | "assistant"; content: string; stepIndex: number }>
		>;
		addMessage(
			contextId: number,
			msg: { role: "user" | "assistant"; content: string; stepIndex: number },
		): Promise<void>;
		getNextQuestion(contextId: number): Promise<string>;
		synthesize(contextId: number): Promise<{
			title: string;
			how_asterisk_writes_for_you: string;
			summary: string;
			full_context_block: string;
			dimensions_json: string;
			key_signals_json: string;
		}>;
	};
	onboarding: {
		isComplete(): Promise<boolean>;
		complete(): Promise<void>;
	};
	apiKey: {
		get(): Promise<string | null>;
		set(key: string): Promise<void>;
		validate(key: string): Promise<{ valid: boolean; error?: string }>;
	};
	settings: {
		get(key: string): Promise<string | null>;
		set(key: string, value: string): Promise<void>;
	};
	accessibility: {
		check(): Promise<boolean>;
		request(): Promise<boolean>;
	};
}

interface Window {
	asterisk: AsteriskRendererAPI;
}
