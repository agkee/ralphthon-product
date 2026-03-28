import { contextBridge, ipcRenderer } from "electron";
import type { Context } from "./db/contexts";

const api = {
	overlay: {
		show: () => ipcRenderer.invoke("overlay:show"),
		hide: () => ipcRenderer.invoke("overlay:hide"),
		onOpened: (callback: () => void) => {
			const handler = () => callback();
			ipcRenderer.on("overlay:opened", handler);
			return () => {
				ipcRenderer.removeListener("overlay:opened", handler);
			};
		},
		generate: (contextId: number, prompt: string): Promise<string | null> =>
			ipcRenderer.invoke("overlay:generate", contextId, prompt),
		cancelGeneration: (): Promise<void> =>
			ipcRenderer.invoke("overlay:cancelGeneration"),
		injectText: (
			text: string,
		): Promise<{ success: boolean; method: string; error?: string }> =>
			ipcRenderer.invoke("overlay:injectText", text),
		onInjectResult: (
			callback: (result: {
				success: boolean;
				method: string;
				error?: string;
			}) => void,
		) => {
			const handler = (
				_event: Electron.IpcRendererEvent,
				result: { success: boolean; method: string; error?: string },
			) => callback(result);
			ipcRenderer.on("overlay:inject-result", handler);
			return () => {
				ipcRenderer.removeListener("overlay:inject-result", handler);
			};
		},
		onGenerateChunk: (callback: (chunk: string) => void) => {
			const handler = (_event: Electron.IpcRendererEvent, chunk: string) =>
				callback(chunk);
			ipcRenderer.on("overlay:generate-chunk", handler);
			return () => {
				ipcRenderer.removeListener("overlay:generate-chunk", handler);
			};
		},
		onGenerateDone: (callback: () => void) => {
			const handler = () => callback();
			ipcRenderer.on("overlay:generate-done", handler);
			return () => {
				ipcRenderer.removeListener("overlay:generate-done", handler);
			};
		},
		onGenerateError: (callback: (error: string) => void) => {
			const handler = (_event: Electron.IpcRendererEvent, error: string) =>
				callback(error);
			ipcRenderer.on("overlay:generate-error", handler);
			return () => {
				ipcRenderer.removeListener("overlay:generate-error", handler);
			};
		},
	},
	contexts: {
		getAll: (): Promise<Context[]> => ipcRenderer.invoke("contexts:getAll"),
		getById: (id: number): Promise<Context | undefined> =>
			ipcRenderer.invoke("contexts:getById", id),
		create: (): Promise<Context> => ipcRenderer.invoke("contexts:create"),
		update: (
			id: number,
			updates: Partial<Omit<Context, "id" | "created_at">>,
		): Promise<Context> => ipcRenderer.invoke("contexts:update", id, updates),
		delete: (id: number): Promise<boolean> =>
			ipcRenderer.invoke("contexts:delete", id),
	},
	interview: {
		getMessages: (
			contextId: number,
		): Promise<
			Array<{ role: "user" | "assistant"; content: string; stepIndex: number }>
		> => ipcRenderer.invoke("interview:getMessages", contextId),
		addMessage: (
			contextId: number,
			msg: { role: "user" | "assistant"; content: string; stepIndex: number },
		): Promise<void> =>
			ipcRenderer.invoke("interview:addMessage", contextId, msg),
		getNextQuestion: (contextId: number): Promise<string> =>
			ipcRenderer.invoke("interview:getNextQuestion", contextId),
		synthesize: (
			contextId: number,
		): Promise<{
			title: string;
			how_asterisk_writes_for_you: string;
			summary: string;
			full_context_block: string;
			dimensions_json: string;
			key_signals_json: string;
		}> => ipcRenderer.invoke("interview:synthesize", contextId),
	},
	onboarding: {
		isComplete: (): Promise<boolean> =>
			ipcRenderer.invoke("onboarding:isComplete"),
		complete: (): Promise<void> => ipcRenderer.invoke("onboarding:complete"),
	},
	apiKey: {
		get: (): Promise<string | null> => ipcRenderer.invoke("apiKey:get"),
		set: (key: string): Promise<void> => ipcRenderer.invoke("apiKey:set", key),
		validate: (key: string): Promise<{ valid: boolean; error?: string }> =>
			ipcRenderer.invoke("apiKey:validate", key),
	},
	settings: {
		get: (key: string): Promise<string | null> =>
			ipcRenderer.invoke("settings:get", key),
		set: (key: string, value: string): Promise<void> =>
			ipcRenderer.invoke("settings:set", key, value),
	},
	accessibility: {
		check: (): Promise<boolean> => ipcRenderer.invoke("accessibility:check"),
		request: (): Promise<boolean> =>
			ipcRenderer.invoke("accessibility:request"),
	},
};

contextBridge.exposeInMainWorld("asterisk", api);

export type AsteriskAPI = typeof api;
