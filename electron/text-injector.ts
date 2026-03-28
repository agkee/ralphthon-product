import { exec } from "node:child_process";
import { clipboard, systemPreferences } from "electron";
import {
	type ClipboardSnapshot,
	restoreClipboard,
	saveClipboard,
} from "./clipboard-preserve";

export interface InjectionResult {
	success: boolean;
	method: "paste-simulation" | "clipboard-only";
	error?: string;
}

/**
 * Get the bundle identifier of the frontmost application via AppleScript.
 * Returns null if the query fails.
 */
export function getFrontmostApp(): Promise<string | null> {
	return new Promise((resolve) => {
		exec(
			'osascript -e \'tell application "System Events" to get bundle identifier of first application process whose frontmost is true\'',
			{ timeout: 2000 },
			(err, stdout) => {
				if (err) {
					resolve(null);
					return;
				}
				const bundleId = stdout.trim();
				resolve(bundleId || null);
			},
		);
	});
}

/**
 * Activate (focus) an application by its bundle identifier.
 */
function activateApp(bundleId: string): Promise<boolean> {
	return new Promise((resolve) => {
		exec(
			`osascript -e 'tell application id "${bundleId}" to activate'`,
			{ timeout: 3000 },
			(err) => {
				resolve(!err);
			},
		);
	});
}

/**
 * Simulate Cmd+V keystroke via AppleScript System Events.
 * Requires Accessibility permission.
 */
function simulatePaste(): Promise<boolean> {
	return new Promise((resolve) => {
		exec(
			'osascript -e \'tell application "System Events" to keystroke "v" using command down\'',
			{ timeout: 3000 },
			(err) => {
				resolve(!err);
			},
		);
	});
}

/**
 * Inject generated text at the cursor in the previously-focused application.
 *
 * Pipeline:
 * 1. Save current clipboard
 * 2. Write generated text to clipboard
 * 3. Restore focus to the previous app
 * 4. Simulate Cmd+V paste
 * 5. Schedule clipboard restoration
 *
 * Falls back to clipboard-only (no paste simulation) if:
 * - Accessibility permission is not granted
 * - No previous app was tracked
 * - Focus restore or paste simulation fails
 */
export async function injectText(
	text: string,
	previousAppBundleId: string | null,
): Promise<InjectionResult> {
	// Save clipboard before we overwrite it
	const snapshot: ClipboardSnapshot = saveClipboard();

	// Write generated text to clipboard
	clipboard.writeText(text);

	// Check if we can do paste simulation
	const hasAccessibility =
		systemPreferences.isTrustedAccessibilityClient(false);

	if (!hasAccessibility || !previousAppBundleId) {
		// Clipboard-only fallback — text is already on clipboard
		scheduleClipboardRestore(snapshot, 10000);
		return {
			success: true,
			method: "clipboard-only",
			error: !hasAccessibility
				? "Accessibility permission not granted"
				: "No previous app tracked",
		};
	}

	// Restore focus to the previous app
	const focused = await activateApp(previousAppBundleId);
	if (!focused) {
		scheduleClipboardRestore(snapshot, 10000);
		return {
			success: true,
			method: "clipboard-only",
			error: "Failed to restore focus to previous app",
		};
	}

	// Delay to let the app fully activate before simulating keystrokes
	await delay(500);

	// Simulate Cmd+V
	const pasted = await simulatePaste();
	if (!pasted) {
		scheduleClipboardRestore(snapshot, 10000);
		return {
			success: true,
			method: "clipboard-only",
			error: "Paste simulation failed",
		};
	}

	// Restore clipboard after paste completes
	scheduleClipboardRestore(snapshot, 500);

	return { success: true, method: "paste-simulation" };
}

function scheduleClipboardRestore(
	snapshot: ClipboardSnapshot,
	delayMs: number,
): void {
	setTimeout(() => {
		restoreClipboard(snapshot);
	}, delayMs);
}

function delay(ms: number): Promise<void> {
	return new Promise((resolve) => setTimeout(resolve, ms));
}
