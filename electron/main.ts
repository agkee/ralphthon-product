import path from "node:path";
import {
	BrowserWindow,
	Tray,
	app,
	globalShortcut,
	ipcMain,
	nativeImage,
	screen,
	systemPreferences,
} from "electron";
import {
	clearCache,
	getCachedContextById,
	getCachedContexts,
	invalidateCache,
	populateCache,
} from "./context-cache";
import { closeDatabase, getDb, openDatabase } from "./db/connection";
import {
	createContext,
	deleteContext,
	getAllContexts,
	getContextById,
	updateContext,
} from "./db/contexts";
import { addMessage, getMessagesByContextId } from "./db/messages";
import { runMigrations } from "./db/schema";
import { getSetting, setSetting } from "./db/settings";
import {
	buildGenerationUserMessage,
	generateText,
	loadGenerationSystemPrompt,
} from "./generation-agent";
import {
	generateNextQuestion,
	loadInterviewSystemPrompt,
} from "./interview-agent";
import { getApiKey, setApiKey } from "./keychain";
import { runSynthesis } from "./synthesis-agent";
import { getFrontmostApp, injectText } from "./text-injector";

let mainWindow: BrowserWindow | null = null;
let overlayWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let previousAppBundleId: string | null = null;

const isDev = !app.isPackaged;

function createMainWindow(): BrowserWindow {
	const win = new BrowserWindow({
		width: 800,
		height: 600,
		show: false,
		titleBarStyle: "hiddenInset",
		trafficLightPosition: { x: 20, y: 20 },
		webPreferences: {
			preload: path.join(__dirname, "preload.js"),
			contextIsolation: true,
			nodeIntegration: false,
		},
	});

	if (isDev) {
		win.loadURL("http://localhost:5173");
	} else {
		win.loadFile(path.join(__dirname, "../dist/index.html"));
	}

	win.on("ready-to-show", () => {
		win.show();
	});

	win.on("close", (e) => {
		e.preventDefault();
		win.hide();
	});

	return win;
}

function createOverlayWindow(): BrowserWindow {
	const win = new BrowserWindow({
		width: 340,
		height: 400,
		show: false,
		frame: false,
		transparent: true,
		alwaysOnTop: true,
		skipTaskbar: true,
		resizable: false,
		hasShadow: false,
		webPreferences: {
			preload: path.join(__dirname, "preload.js"),
			contextIsolation: true,
			nodeIntegration: false,
		},
	});

	if (isDev) {
		win.loadURL("http://localhost:5173/#/overlay");
	} else {
		win.loadFile(path.join(__dirname, "../dist/index.html"), {
			hash: "/overlay",
		});
	}

	// Dismiss overlay on click-outside (blur)
	win.on("blur", () => {
		if (win.isVisible()) {
			win.hide();
		}
	});

	return win;
}

function createTray(): Tray {
	const icon = nativeImage.createEmpty();
	const t = new Tray(icon);
	t.setTitle("✱");
	t.setToolTip("Asterisk*");

	t.on("click", () => {
		if (mainWindow) {
			if (mainWindow.isVisible()) {
				mainWindow.focus();
			} else {
				mainWindow.show();
			}
		}
	});

	return t;
}

// IPC handlers for overlay window management
ipcMain.handle("overlay:show", () => {
	overlayWindow?.show();
});

ipcMain.handle("overlay:hide", () => {
	overlayWindow?.hide();
});

// IPC handlers for context data (cache-backed for overlay speed)
ipcMain.handle("contexts:getAll", () => {
	return getCachedContexts() ?? getAllContexts(getDb());
});

ipcMain.handle("contexts:getById", (_event, id: number) => {
	return getCachedContextById(id) ?? getContextById(getDb(), id);
});

ipcMain.handle("contexts:create", () => {
	const ctx = createContext(getDb(), {
		title: "Untitled",
		summary: "",
		full_context_block: "",
		status: "interviewing",
	});
	invalidateCache(getDb());
	return ctx;
});

ipcMain.handle("contexts:delete", (_event, id: number) => {
	const result = deleteContext(getDb(), id);
	invalidateCache(getDb());
	return result;
});

// IPC handlers for interview messages
ipcMain.handle("interview:getMessages", (_event, contextId: number) => {
	const msgs = getMessagesByContextId(getDb(), contextId);
	return msgs.map((m) => ({
		role: m.role as "user" | "assistant",
		content: m.content,
		stepIndex: m.step_index,
	}));
});

ipcMain.handle(
	"interview:addMessage",
	(
		_event,
		contextId: number,
		msg: { role: string; content: string; stepIndex: number },
	) => {
		addMessage(getDb(), {
			context_id: contextId,
			role: msg.role as "user" | "assistant" | "system",
			content: msg.content,
			step_index: msg.stepIndex,
		});
	},
);

ipcMain.handle(
	"interview:getNextQuestion",
	async (_event, contextId: number) => {
		const apiKey = await getApiKey();
		if (!apiKey) {
			throw new Error("No API key configured. Complete onboarding first.");
		}

		const appRoot = isDev
			? path.join(__dirname, "..")
			: path.join(process.resourcesPath, "app.asar.unpacked");
		const systemPrompt = loadInterviewSystemPrompt(appRoot);
		const dbMessages = getMessagesByContextId(getDb(), contextId);

		return generateNextQuestion(apiKey, systemPrompt, dbMessages);
	},
);

// IPC handler for context update
ipcMain.handle(
	"contexts:update",
	(_event, id: number, updates: Record<string, unknown>) => {
		const result = updateContext(getDb(), id, updates);
		invalidateCache(getDb());
		return result;
	},
);

// IPC handler for interview synthesis
ipcMain.handle("interview:synthesize", async (_event, contextId: number) => {
	const apiKey = await getApiKey();
	if (!apiKey) {
		throw new Error("No API key configured. Complete onboarding first.");
	}

	// Set status to synthesizing
	updateContext(getDb(), contextId, { status: "synthesizing" });

	const appRoot = isDev
		? path.join(__dirname, "..")
		: path.join(process.resourcesPath, "app.asar.unpacked");
	const dbMessages = getMessagesByContextId(getDb(), contextId);

	let result: Awaited<ReturnType<typeof runSynthesis>>;
	try {
		result = await runSynthesis(apiKey, appRoot, dbMessages);
	} catch (err) {
		// Roll back status so the context isn't stuck in "synthesizing"
		updateContext(getDb(), contextId, { status: "interviewing" });
		throw err;
	}

	// Update context with synthesis results
	updateContext(getDb(), contextId, {
		title: result.title,
		summary: result.summary,
		how_asterisk_writes_for_you: result.how_asterisk_writes_for_you,
		full_context_block: result.full_context_block,
		dimensions_json: result.dimensions_json,
		key_signals_json: result.key_signals_json,
		status: "complete",
	});
	invalidateCache(getDb());

	return result;
});

// IPC handlers for settings
ipcMain.handle("settings:get", (_event, key: string) => {
	return getSetting(getDb(), key);
});

ipcMain.handle("settings:set", (_event, key: string, value: string) => {
	setSetting(getDb(), key, value);
});

// IPC handler for overlay text generation (streaming via events)
let activeGenerationAbort: AbortController | null = null;

ipcMain.handle(
	"overlay:generate",
	async (_event, contextId: number, userPrompt: string) => {
		const apiKey = await getApiKey();
		if (!apiKey) {
			throw new Error("No API key configured. Complete onboarding first.");
		}

		const context =
			getCachedContextById(contextId) ?? getContextById(getDb(), contextId);
		if (!context) {
			throw new Error(`Context ${contextId} not found`);
		}

		const appRoot = isDev
			? path.join(__dirname, "..")
			: path.join(process.resourcesPath, "app.asar.unpacked");
		const systemPrompt = loadGenerationSystemPrompt(appRoot);
		const wordCount = getSetting(getDb(), "generation_word_count");
		const wordCountGuidance = wordCount
			? `\n\nWord count guidance: aim for approximately ${wordCount} words.`
			: "";
		const userMessage = buildGenerationUserMessage(
			context.number,
			context.title,
			context.full_context_block,
			userPrompt + wordCountGuidance,
		);

		// Abort any previous generation
		if (activeGenerationAbort) {
			activeGenerationAbort.abort();
		}
		activeGenerationAbort = new AbortController();
		const { signal } = activeGenerationAbort;

		try {
			const fullText = await generateText(
				apiKey,
				systemPrompt,
				userMessage,
				(chunk) => {
					overlayWindow?.webContents.send("overlay:generate-chunk", chunk);
				},
				signal,
			);
			overlayWindow?.webContents.send("overlay:generate-done");
			return fullText;
		} catch (err) {
			if ((err as Error).name === "AbortError") {
				return null;
			}
			overlayWindow?.webContents.send(
				"overlay:generate-error",
				(err as Error).message,
			);
			throw err;
		} finally {
			activeGenerationAbort = null;
		}
	},
);

ipcMain.handle("overlay:cancelGeneration", () => {
	if (activeGenerationAbort) {
		activeGenerationAbort.abort();
		activeGenerationAbort = null;
	}
});

// IPC handler for text injection at cursor
ipcMain.handle("overlay:injectText", async (_event, text: string) => {
	// Hide overlay before injecting
	overlayWindow?.hide();

	// Wait for overlay to fully hide before restoring focus
	await new Promise((r) => setTimeout(r, 200));

	const result = await injectText(text, previousAppBundleId);

	// Notify renderer of injection result
	overlayWindow?.webContents.send("overlay:inject-result", result);

	return result;
});

// IPC handlers for onboarding
ipcMain.handle("onboarding:isComplete", () => {
	return getSetting(getDb(), "onboarding_complete") === "true";
});

ipcMain.handle("onboarding:complete", () => {
	setSetting(getDb(), "onboarding_complete", "true");
});

// IPC handlers for API key (keychain)
ipcMain.handle("apiKey:get", async () => {
	return getApiKey();
});

ipcMain.handle("apiKey:set", async (_event, key: string) => {
	await setApiKey(key);
});

ipcMain.handle("apiKey:validate", async (_event, key: string) => {
	try {
		const response = await fetch("https://api.openai.com/v1/models", {
			method: "GET",
			headers: { Authorization: `Bearer ${key}` },
		});
		return { valid: response.status === 200 };
	} catch {
		return { valid: false, error: "Network error" };
	}
});

// IPC handler for accessibility check
ipcMain.handle("accessibility:check", () => {
	return systemPreferences.isTrustedAccessibilityClient(false);
});

ipcMain.handle("accessibility:request", () => {
	return systemPreferences.isTrustedAccessibilityClient(true);
});

export const SHORTCUT_ACCELERATOR = "CommandOrControl+Shift+8";

export async function toggleOverlay(): Promise<void> {
	if (!overlayWindow) return;
	if (overlayWindow.isVisible()) {
		overlayWindow.hide();
	} else {
		// Capture the frontmost app before we steal focus
		previousAppBundleId = await getFrontmostApp();

		// Position overlay near the cursor on the active display
		const cursorPoint = screen.getCursorScreenPoint();
		const display = screen.getDisplayNearestPoint(cursorPoint);
		const { width: dw, height: dh } = display.workAreaSize;
		const { x: dx, y: dy } = display.workArea;
		const [ow, oh] = overlayWindow.getSize();

		// Center horizontally on cursor, clamp to display bounds
		let x = cursorPoint.x - Math.round(ow / 2);
		let y = cursorPoint.y + 20; // slightly below cursor

		// Clamp to work area
		x = Math.max(dx, Math.min(x, dx + dw - ow));
		y = Math.max(dy, Math.min(y, dy + dh - oh));

		overlayWindow.setPosition(x, y);

		// Notify renderer to refresh context list
		overlayWindow.webContents.send("overlay:opened");
		overlayWindow.show();
	}
}

export function registerGlobalShortcut(): boolean {
	return globalShortcut.register(SHORTCUT_ACCELERATOR, toggleOverlay);
}

app.whenReady().then(() => {
	const db = openDatabase();
	runMigrations(db);
	populateCache(db);

	mainWindow = createMainWindow();
	overlayWindow = createOverlayWindow();
	tray = createTray();

	const registered = registerGlobalShortcut();
	if (!registered) {
		console.error(
			`Failed to register global shortcut: ${SHORTCUT_ACCELERATOR}`,
		);
	}
});

app.on("window-all-closed", () => {
	// On macOS, keep app running in background
});

app.on("before-quit", () => {
	globalShortcut.unregisterAll();
	clearCache();
	// Allow windows to actually close on quit
	mainWindow?.removeAllListeners("close");
	overlayWindow?.removeAllListeners("close");
	closeDatabase();
});
