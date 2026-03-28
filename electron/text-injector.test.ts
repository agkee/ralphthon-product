// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";

const {
	mockExec,
	mockClipboardWriteText,
	mockClipboardReadText,
	mockClipboardReadHTML,
	mockClipboardReadRTF,
	mockClipboardReadImage,
	mockClipboardClear,
	mockClipboardWrite,
	mockIsTrustedAccessibilityClient,
} = vi.hoisted(() => ({
	mockExec: vi.fn(),
	mockClipboardWriteText: vi.fn(),
	mockClipboardReadText: vi.fn().mockReturnValue(""),
	mockClipboardReadHTML: vi.fn().mockReturnValue(""),
	mockClipboardReadRTF: vi.fn().mockReturnValue(""),
	mockClipboardReadImage: vi
		.fn()
		.mockReturnValue({ isEmpty: () => true }),
	mockClipboardClear: vi.fn(),
	mockClipboardWrite: vi.fn(),
	mockIsTrustedAccessibilityClient: vi.fn().mockReturnValue(true),
}));

vi.mock("node:child_process", () => ({
	exec: mockExec,
}));

vi.mock("electron", () => ({
	clipboard: {
		readText: mockClipboardReadText,
		readHTML: mockClipboardReadHTML,
		readRTF: mockClipboardReadRTF,
		readImage: mockClipboardReadImage,
		writeText: mockClipboardWriteText,
		clear: mockClipboardClear,
		write: mockClipboardWrite,
	},
	nativeImage: {
		createEmpty: vi.fn().mockReturnValue({ isEmpty: () => true }),
	},
	systemPreferences: {
		isTrustedAccessibilityClient: mockIsTrustedAccessibilityClient,
	},
}));

import { getFrontmostApp, injectText } from "./text-injector";

beforeEach(() => {
	vi.clearAllMocks();
	vi.useFakeTimers();
	mockIsTrustedAccessibilityClient.mockReturnValue(true);
});

describe("getFrontmostApp", () => {
	it("returns bundle identifier on success", async () => {
		mockExec.mockImplementation(
			(_cmd: string, _opts: unknown, cb: Function) => {
				cb(null, "com.apple.Safari\n", "");
			},
		);

		const result = await getFrontmostApp();
		expect(result).toBe("com.apple.Safari");
	});

	it("returns null on error", async () => {
		mockExec.mockImplementation(
			(_cmd: string, _opts: unknown, cb: Function) => {
				cb(new Error("osascript failed"), "", "");
			},
		);

		const result = await getFrontmostApp();
		expect(result).toBeNull();
	});

	it("returns null for empty output", async () => {
		mockExec.mockImplementation(
			(_cmd: string, _opts: unknown, cb: Function) => {
				cb(null, "", "");
			},
		);

		const result = await getFrontmostApp();
		expect(result).toBeNull();
	});
});

describe("injectText", () => {
	function mockExecSuccess() {
		mockExec.mockImplementation(
			(_cmd: string, _opts: unknown, cb: Function) => {
				cb(null, "", "");
			},
		);
	}

	it("writes generated text to clipboard", async () => {
		mockExecSuccess();
		const promise = injectText("Hello world", "com.apple.Safari");
		await vi.advanceTimersByTimeAsync(200);
		const result = await promise;

		expect(mockClipboardWriteText).toHaveBeenCalledWith("Hello world");
		expect(result.success).toBe(true);
	});

	it("uses paste-simulation when accessibility is granted", async () => {
		mockExecSuccess();
		const promise = injectText("Hello world", "com.apple.Safari");
		await vi.advanceTimersByTimeAsync(200);
		const result = await promise;

		expect(result.method).toBe("paste-simulation");
		// Should have called osascript for activate and keystroke
		expect(mockExec).toHaveBeenCalledTimes(2);
	});

	it("falls back to clipboard-only without accessibility", async () => {
		mockIsTrustedAccessibilityClient.mockReturnValue(false);
		mockExecSuccess();

		const promise = injectText("Hello world", "com.apple.Safari");
		const result = await promise;

		expect(result.method).toBe("clipboard-only");
		expect(result.error).toContain("Accessibility");
	});

	it("falls back to clipboard-only without previous app", async () => {
		mockExecSuccess();
		const promise = injectText("Hello world", null);
		const result = await promise;

		expect(result.method).toBe("clipboard-only");
		expect(result.error).toContain("No previous app");
	});

	it("falls back to clipboard-only when focus restore fails", async () => {
		mockExec.mockImplementation(
			(_cmd: string, _opts: unknown, cb: Function) => {
				cb(new Error("activate failed"), "", "");
			},
		);

		const promise = injectText("Hello world", "com.apple.Safari");
		const result = await promise;

		expect(result.method).toBe("clipboard-only");
		expect(result.error).toContain("Failed to restore focus");
	});

	it("falls back to clipboard-only when paste simulation fails", async () => {
		let callCount = 0;
		mockExec.mockImplementation(
			(_cmd: string, _opts: unknown, cb: Function) => {
				callCount++;
				if (callCount === 1) {
					// activateApp succeeds
					cb(null, "", "");
				} else {
					// simulatePaste fails
					cb(new Error("keystroke failed"), "", "");
				}
			},
		);

		const promise = injectText("Hello world", "com.apple.Safari");
		await vi.advanceTimersByTimeAsync(200);
		const result = await promise;

		expect(result.method).toBe("clipboard-only");
		expect(result.error).toContain("Paste simulation failed");
	});

	it("schedules clipboard restore after successful paste", async () => {
		mockExecSuccess();
		mockClipboardReadText.mockReturnValue("original text");

		const promise = injectText("Hello world", "com.apple.Safari");
		await vi.advanceTimersByTimeAsync(200);
		await promise;

		// Clear call count before the scheduled restore
		const clearCountBefore = mockClipboardClear.mock.calls.length;
		vi.advanceTimersByTime(500);
		// restoreClipboard calls clear, so count should increase
		expect(mockClipboardClear.mock.calls.length).toBeGreaterThan(
			clearCountBefore,
		);
	});

	it("schedules longer clipboard restore for fallback mode", async () => {
		mockIsTrustedAccessibilityClient.mockReturnValue(false);
		mockExecSuccess();

		const promise = injectText("Hello world", "com.apple.Safari");
		await promise;

		// Clear call count before the scheduled restore
		const clearCountBefore = mockClipboardClear.mock.calls.length;
		vi.advanceTimersByTime(10000);
		expect(mockClipboardClear.mock.calls.length).toBeGreaterThan(
			clearCountBefore,
		);
	});

	it("constructs correct AppleScript for activation", async () => {
		mockExecSuccess();
		const promise = injectText("Hello world", "com.apple.TextEdit");
		await vi.advanceTimersByTimeAsync(200);
		await promise;

		const activateCall = mockExec.mock.calls[0][0];
		expect(activateCall).toContain("com.apple.TextEdit");
		expect(activateCall).toContain("activate");
	});
});
