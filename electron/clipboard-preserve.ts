import { clipboard, nativeImage } from "electron";

/**
 * Snapshot of clipboard contents that can be saved and restored.
 * Supports text, HTML, RTF, and image formats.
 */
export interface ClipboardSnapshot {
	text: string;
	html: string;
	rtf: string;
	hasImage: boolean;
	image: Electron.NativeImage | null;
}

/**
 * Capture the current clipboard contents across all supported formats.
 */
export function saveClipboard(): ClipboardSnapshot {
	const text = clipboard.readText();
	const html = clipboard.readHTML();
	const rtf = clipboard.readRTF();
	const image = clipboard.readImage();
	const hasImage = !image.isEmpty();

	return {
		text,
		html,
		rtf,
		hasImage,
		image: hasImage ? image : null,
	};
}

/**
 * Restore previously captured clipboard contents.
 * Writes back whichever formats were present in the snapshot.
 */
export function restoreClipboard(snapshot: ClipboardSnapshot): void {
	// Clear first to avoid stale mixed formats
	clipboard.clear();

	if (snapshot.hasImage && snapshot.image) {
		clipboard.writeImage(snapshot.image);
	}

	// Write text formats — clipboard.write merges them in one call
	const writeData: Electron.Data = {};
	if (snapshot.text) writeData.text = snapshot.text;
	if (snapshot.html) writeData.html = snapshot.html;
	if (snapshot.rtf) writeData.rtf = snapshot.rtf;

	if (Object.keys(writeData).length > 0) {
		clipboard.write(writeData);
	}
}

/**
 * Write text to clipboard for paste injection, then schedule
 * restoration of the original contents after a delay.
 *
 * @param text - The generated text to inject via clipboard
 * @param snapshot - The saved clipboard state to restore
 * @param delayMs - Milliseconds to wait before restoring (default 500ms,
 *   enough time for the paste simulation to complete)
 * @returns A promise that resolves when restoration is complete
 */
export function writeAndScheduleRestore(
	text: string,
	snapshot: ClipboardSnapshot,
	delayMs = 500,
): Promise<void> {
	clipboard.writeText(text);

	return new Promise((resolve) => {
		setTimeout(() => {
			restoreClipboard(snapshot);
			resolve();
		}, delayMs);
	});
}
