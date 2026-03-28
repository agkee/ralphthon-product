// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from "vitest";

const {
	mockReadText,
	mockReadHTML,
	mockReadRTF,
	mockReadImage,
	mockWriteText,
	mockWriteImage,
	mockWrite,
	mockClear,
} = vi.hoisted(() => ({
	mockReadText: vi.fn().mockReturnValue(""),
	mockReadHTML: vi.fn().mockReturnValue(""),
	mockReadRTF: vi.fn().mockReturnValue(""),
	mockReadImage: vi.fn().mockReturnValue({ isEmpty: () => true }),
	mockWriteText: vi.fn(),
	mockWriteImage: vi.fn(),
	mockWrite: vi.fn(),
	mockClear: vi.fn(),
}));

vi.mock("electron", () => ({
	clipboard: {
		readText: mockReadText,
		readHTML: mockReadHTML,
		readRTF: mockReadRTF,
		readImage: mockReadImage,
		writeText: mockWriteText,
		writeImage: mockWriteImage,
		write: mockWrite,
		clear: mockClear,
	},
	nativeImage: {
		createEmpty: vi.fn().mockReturnValue({ isEmpty: () => true }),
	},
}));

import type { ClipboardSnapshot } from "./clipboard-preserve";
import {
	restoreClipboard,
	saveClipboard,
	writeAndScheduleRestore,
} from "./clipboard-preserve";

describe("clipboard-preserve", () => {
	beforeEach(() => {
		vi.useRealTimers();
		vi.clearAllMocks();
		vi.useFakeTimers();
	});

	afterEach(() => {
		vi.useRealTimers();
	});

	describe("saveClipboard", () => {
		it("captures text-only clipboard", () => {
			mockReadText.mockReturnValue("hello world");
			mockReadHTML.mockReturnValue("");
			mockReadRTF.mockReturnValue("");
			mockReadImage.mockReturnValue({ isEmpty: () => true });

			const snapshot = saveClipboard();

			expect(snapshot.text).toBe("hello world");
			expect(snapshot.html).toBe("");
			expect(snapshot.rtf).toBe("");
			expect(snapshot.hasImage).toBe(false);
			expect(snapshot.image).toBeNull();
		});

		it("captures rich text clipboard with HTML and RTF", () => {
			mockReadText.mockReturnValue("styled text");
			mockReadHTML.mockReturnValue("<b>styled text</b>");
			mockReadRTF.mockReturnValue("{\\rtf1 styled text}");
			mockReadImage.mockReturnValue({ isEmpty: () => true });

			const snapshot = saveClipboard();

			expect(snapshot.text).toBe("styled text");
			expect(snapshot.html).toBe("<b>styled text</b>");
			expect(snapshot.rtf).toBe("{\\rtf1 styled text}");
			expect(snapshot.hasImage).toBe(false);
		});

		it("captures image clipboard", () => {
			const fakeImage = { isEmpty: () => false, toPNG: () => Buffer.from([]) };
			mockReadText.mockReturnValue("");
			mockReadHTML.mockReturnValue("");
			mockReadRTF.mockReturnValue("");
			mockReadImage.mockReturnValue(fakeImage);

			const snapshot = saveClipboard();

			expect(snapshot.hasImage).toBe(true);
			expect(snapshot.image).toBe(fakeImage);
		});

		it("captures empty clipboard without errors", () => {
			mockReadText.mockReturnValue("");
			mockReadHTML.mockReturnValue("");
			mockReadRTF.mockReturnValue("");
			mockReadImage.mockReturnValue({ isEmpty: () => true });

			const snapshot = saveClipboard();

			expect(snapshot.text).toBe("");
			expect(snapshot.hasImage).toBe(false);
		});
	});

	describe("restoreClipboard", () => {
		it("restores text-only snapshot", () => {
			const snapshot: ClipboardSnapshot = {
				text: "original text",
				html: "",
				rtf: "",
				hasImage: false,
				image: null,
			};

			restoreClipboard(snapshot);

			expect(mockClear).toHaveBeenCalledOnce();
			expect(mockWrite).toHaveBeenCalledWith({ text: "original text" });
			expect(mockWriteImage).not.toHaveBeenCalled();
		});

		it("restores rich text with all formats", () => {
			const snapshot: ClipboardSnapshot = {
				text: "rich",
				html: "<em>rich</em>",
				rtf: "{\\rtf1 rich}",
				hasImage: false,
				image: null,
			};

			restoreClipboard(snapshot);

			expect(mockClear).toHaveBeenCalledOnce();
			expect(mockWrite).toHaveBeenCalledWith({
				text: "rich",
				html: "<em>rich</em>",
				rtf: "{\\rtf1 rich}",
			});
		});

		it("restores image snapshot", () => {
			const fakeImage = { isEmpty: () => false } as Electron.NativeImage;
			const snapshot: ClipboardSnapshot = {
				text: "",
				html: "",
				rtf: "",
				hasImage: true,
				image: fakeImage,
			};

			restoreClipboard(snapshot);

			expect(mockClear).toHaveBeenCalledOnce();
			expect(mockWriteImage).toHaveBeenCalledWith(fakeImage);
		});

		it("handles empty snapshot gracefully", () => {
			const snapshot: ClipboardSnapshot = {
				text: "",
				html: "",
				rtf: "",
				hasImage: false,
				image: null,
			};

			restoreClipboard(snapshot);

			expect(mockClear).toHaveBeenCalledOnce();
			expect(mockWrite).not.toHaveBeenCalled();
			expect(mockWriteImage).not.toHaveBeenCalled();
		});
	});

	describe("writeAndScheduleRestore", () => {
		it("writes generated text to clipboard immediately", () => {
			const snapshot: ClipboardSnapshot = {
				text: "original",
				html: "",
				rtf: "",
				hasImage: false,
				image: null,
			};

			writeAndScheduleRestore("generated text", snapshot);

			expect(mockWriteText).toHaveBeenCalledWith("generated text");
		});

		it("restores original clipboard after delay", async () => {
			const snapshot: ClipboardSnapshot = {
				text: "original",
				html: "",
				rtf: "",
				hasImage: false,
				image: null,
			};

			const promise = writeAndScheduleRestore("generated", snapshot, 300);

			// Not restored yet
			expect(mockClear).not.toHaveBeenCalled();

			vi.advanceTimersByTime(300);
			await promise;

			// Now restored
			expect(mockClear).toHaveBeenCalledOnce();
			expect(mockWrite).toHaveBeenCalledWith({ text: "original" });
		});

		it("uses default 500ms delay", async () => {
			const snapshot: ClipboardSnapshot = {
				text: "saved",
				html: "",
				rtf: "",
				hasImage: false,
				image: null,
			};

			const promise = writeAndScheduleRestore("injected", snapshot);

			vi.advanceTimersByTime(499);
			expect(mockClear).not.toHaveBeenCalled();

			vi.advanceTimersByTime(1);
			await promise;

			expect(mockClear).toHaveBeenCalledOnce();
		});

		it("preserves rich text through write-and-restore cycle", async () => {
			const snapshot: ClipboardSnapshot = {
				text: "rich content",
				html: "<p>rich content</p>",
				rtf: "{\\rtf1 rich content}",
				hasImage: false,
				image: null,
			};

			const promise = writeAndScheduleRestore("plain injection", snapshot);

			// Injection happened
			expect(mockWriteText).toHaveBeenCalledWith("plain injection");

			vi.advanceTimersByTime(500);
			await promise;

			// All formats restored
			expect(mockWrite).toHaveBeenCalledWith({
				text: "rich content",
				html: "<p>rich content</p>",
				rtf: "{\\rtf1 rich content}",
			});
		});
	});
});
