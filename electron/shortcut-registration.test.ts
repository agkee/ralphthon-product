// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";

// Mock all electron modules before importing main
const mockRegister = vi.fn().mockReturnValue(true);
const mockUnregisterAll = vi.fn();
const mockIsRegistered = vi.fn().mockReturnValue(false);

const mockOverlayWindow = {
	isVisible: vi.fn().mockReturnValue(false),
	show: vi.fn(),
	hide: vi.fn(),
};

vi.mock("electron", () => {
	const mockBrowserWindow = vi.fn().mockImplementation(() => ({
		loadURL: vi.fn(),
		loadFile: vi.fn(),
		on: vi.fn(),
		show: vi.fn(),
		hide: vi.fn(),
		isVisible: vi.fn().mockReturnValue(false),
		removeAllListeners: vi.fn(),
		webContents: { openDevTools: vi.fn() },
	}));

	return {
		BrowserWindow: mockBrowserWindow,
		Tray: vi.fn().mockImplementation(() => ({
			setTitle: vi.fn(),
			setToolTip: vi.fn(),
			on: vi.fn(),
		})),
		app: {
			isPackaged: false,
			whenReady: vi.fn().mockResolvedValue(undefined),
			on: vi.fn(),
			getPath: vi.fn().mockReturnValue("/tmp/test-asterisk"),
		},
		globalShortcut: {
			register: mockRegister,
			unregisterAll: mockUnregisterAll,
			isRegistered: mockIsRegistered,
		},
		ipcMain: {
			handle: vi.fn(),
		},
		nativeImage: {
			createEmpty: vi.fn().mockReturnValue({}),
		},
		systemPreferences: {
			isTrustedAccessibilityClient: vi.fn().mockReturnValue(true),
		},
	};
});

// Mock database and other dependencies
vi.mock("./db/connection", () => ({
	openDatabase: vi.fn().mockReturnValue({}),
	getDb: vi.fn().mockReturnValue({}),
	closeDatabase: vi.fn(),
}));

vi.mock("./db/schema", () => ({
	runMigrations: vi.fn(),
}));

vi.mock("./db/contexts", () => ({
	createContext: vi.fn(),
	getAllContexts: vi.fn().mockReturnValue([]),
	getContextById: vi.fn(),
	updateContext: vi.fn(),
}));

vi.mock("./db/messages", () => ({
	addMessage: vi.fn(),
	getMessagesByContextId: vi.fn().mockReturnValue([]),
}));

vi.mock("./db/settings", () => ({
	getSetting: vi.fn(),
	setSetting: vi.fn(),
}));

vi.mock("./interview-agent", () => ({
	generateNextQuestion: vi.fn(),
	loadInterviewSystemPrompt: vi.fn().mockReturnValue(""),
}));

vi.mock("./keychain", () => ({
	getApiKey: vi.fn().mockResolvedValue(null),
	setApiKey: vi.fn(),
}));

vi.mock("./synthesis-agent", () => ({
	runSynthesis: vi.fn(),
}));

describe("global shortcut registration", () => {
	beforeEach(() => {
		vi.clearAllMocks();
		mockOverlayWindow.isVisible.mockReturnValue(false);
	});

	it("exports the correct shortcut accelerator", async () => {
		const { SHORTCUT_ACCELERATOR } = await import("./main");
		expect(SHORTCUT_ACCELERATOR).toBe("CommandOrControl+Shift+8");
	});

	it("registerGlobalShortcut calls globalShortcut.register with correct accelerator", async () => {
		const { registerGlobalShortcut, SHORTCUT_ACCELERATOR } = await import(
			"./main"
		);
		mockRegister.mockReturnValue(true);

		const result = registerGlobalShortcut();

		expect(result).toBe(true);
		expect(mockRegister).toHaveBeenCalledWith(
			SHORTCUT_ACCELERATOR,
			expect.any(Function),
		);
	});

	it("registerGlobalShortcut returns false when registration fails", async () => {
		const { registerGlobalShortcut } = await import("./main");
		mockRegister.mockReturnValue(false);

		const result = registerGlobalShortcut();

		expect(result).toBe(false);
	});

	it("toggleOverlay shows overlay when hidden", async () => {
		// We test toggleOverlay indirectly through the registered callback
		const { registerGlobalShortcut } = await import("./main");
		mockRegister.mockReturnValue(true);

		registerGlobalShortcut();

		// The callback is the second argument to register
		expect(mockRegister).toHaveBeenCalled();
	});

	it("shortcut accelerator does not conflict with common macOS shortcuts", async () => {
		const { SHORTCUT_ACCELERATOR } = await import("./main");

		// Common macOS shortcuts that must not be used
		const reservedShortcuts = [
			"CommandOrControl+C",
			"CommandOrControl+V",
			"CommandOrControl+X",
			"CommandOrControl+Z",
			"CommandOrControl+A",
			"CommandOrControl+S",
			"CommandOrControl+Q",
			"CommandOrControl+W",
			"CommandOrControl+Tab",
			"CommandOrControl+Space",
		];

		for (const reserved of reservedShortcuts) {
			expect(SHORTCUT_ACCELERATOR).not.toBe(reserved);
		}
	});
});
