import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { OverlayRoot } from "./OverlayRoot";

const mockContexts = [
	{
		id: 1,
		number: 1,
		title: "Startup Voice",
		summary: "How I pitch my startup",
		status: "complete" as const,
		how_asterisk_writes_for_you: null,
		full_context_block: "",
		dimensions_json: null,
		key_signals_json: null,
		created_at: "",
		updated_at: "",
	},
	{
		id: 2,
		number: 2,
		title: "Professional Tone",
		summary: "Formal business writing",
		status: "complete" as const,
		how_asterisk_writes_for_you: null,
		full_context_block: "",
		dimensions_json: null,
		key_signals_json: null,
		created_at: "",
		updated_at: "",
	},
	{
		id: 3,
		number: 3,
		title: "In Progress",
		summary: "",
		status: "interviewing" as const,
		how_asterisk_writes_for_you: null,
		full_context_block: "",
		dimensions_json: null,
		key_signals_json: null,
		created_at: "",
		updated_at: "",
	},
];

let onOpenedCallback: (() => void) | null = null;
let chunkCallback: ((chunk: string) => void) | null = null;
let doneCallback: (() => void) | null = null;

beforeEach(() => {
	onOpenedCallback = null;
	chunkCallback = null;
	doneCallback = null;
	Object.defineProperty(window, "asterisk", {
		value: {
			overlay: {
				show: vi.fn(),
				hide: vi.fn(),
				onOpened: vi.fn((cb: () => void) => {
					onOpenedCallback = cb;
					return vi.fn();
				}),
				generate: vi.fn().mockResolvedValue("Generated text"),
				cancelGeneration: vi.fn(),
				injectText: vi.fn().mockResolvedValue({
					success: true,
					method: "paste-simulation",
				}),
				onInjectResult: vi.fn(() => vi.fn()),
				onGenerateChunk: vi.fn((cb: (chunk: string) => void) => {
					chunkCallback = cb;
					return vi.fn();
				}),
				onGenerateDone: vi.fn((cb: () => void) => {
					doneCallback = cb;
					return vi.fn();
				}),
				onGenerateError: vi.fn(() => vi.fn()),
			},
			contexts: {
				getAll: vi.fn().mockResolvedValue(mockContexts),
				getById: vi.fn(),
				create: vi.fn(),
				update: vi.fn(),
			},
			interview: {
				getMessages: vi.fn(),
				addMessage: vi.fn(),
				getNextQuestion: vi.fn(),
				synthesize: vi.fn(),
			},
			onboarding: {
				isComplete: vi.fn().mockResolvedValue(true),
				complete: vi.fn(),
			},
			apiKey: { get: vi.fn(), set: vi.fn(), validate: vi.fn() },
			accessibility: { check: vi.fn(), request: vi.fn() },
		},
		writable: true,
		configurable: true,
	});
});

describe("OverlayRoot", () => {
	it("shows context selector initially", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});
		expect(screen.getByText("Quick Invoke")).toBeInTheDocument();
	});

	it("only shows complete contexts", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});
		expect(screen.getByText("Professional Tone")).toBeInTheDocument();
		expect(screen.queryByText("In Progress")).not.toBeInTheDocument();
	});

	it("transitions to prompt phase on context selection", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Startup Voice"));
		expect(screen.getByText(/\*1 Startup Voice/)).toBeInTheDocument();
	});

	it("dismisses on Escape", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});
		fireEvent.keyDown(window, { key: "Escape" });
		expect(window.asterisk.overlay.hide).toHaveBeenCalled();
	});

	it("resets to selecting phase when overlay reopened", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});

		// Select a context to move to prompting phase
		fireEvent.click(screen.getByText("Startup Voice"));
		expect(screen.getByText(/\*1 Startup Voice/)).toBeInTheDocument();

		// Simulate overlay reopened
		if (onOpenedCallback) onOpenedCallback();
		await waitFor(() => {
			// Should be back in selecting phase with context list
			expect(screen.getByText("Professional Tone")).toBeInTheDocument();
		});
	});

	it("shows empty state when no complete contexts", async () => {
		window.asterisk.contexts.getAll = vi.fn().mockResolvedValue([]);
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("No contexts yet")).toBeInTheDocument();
		});
	});

	it("shows post-insertion confirmation with Back and Done after injection", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});

		// Select context
		fireEvent.click(screen.getByText("Startup Voice"));
		expect(screen.getByPlaceholderText("What's this * for?")).toBeInTheDocument();

		// Submit prompt
		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "Write an email" } });
		fireEvent.keyDown(input, { key: "Enter" });

		// Simulate generation
		if (chunkCallback) chunkCallback("Generated email text");
		if (doneCallback) doneCallback();

		// Wait for injection and confirmation
		await waitFor(() => {
			expect(screen.getByText("Back")).toBeInTheDocument();
			expect(screen.getByText("Done")).toBeInTheDocument();
		});
		expect(screen.getByText(/Inserted at cursor/)).toBeInTheDocument();
		expect(window.asterisk.overlay.show).toHaveBeenCalled();
	});

	it("Back button returns to context selector", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});

		// Go through full flow: select → prompt → generate → inject
		fireEvent.click(screen.getByText("Startup Voice"));
		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		if (chunkCallback) chunkCallback("text");
		if (doneCallback) doneCallback();

		await waitFor(() => {
			expect(screen.getByText("Back")).toBeInTheDocument();
		});

		fireEvent.click(screen.getByText("Back"));

		// Should be back in selecting phase
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});
	});

	it("Done button dismisses overlay", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});

		fireEvent.click(screen.getByText("Startup Voice"));
		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		if (chunkCallback) chunkCallback("text");
		if (doneCallback) doneCallback();

		await waitFor(() => {
			expect(screen.getByText("Done")).toBeInTheDocument();
		});

		fireEvent.click(screen.getByText("Done"));
		expect(window.asterisk.overlay.hide).toHaveBeenCalled();
	});

	it("Escape dismisses from confirmed phase", async () => {
		render(<OverlayRoot />);
		await waitFor(() => {
			expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		});

		fireEvent.click(screen.getByText("Startup Voice"));
		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		if (chunkCallback) chunkCallback("text");
		if (doneCallback) doneCallback();

		await waitFor(() => {
			expect(screen.getByText("Done")).toBeInTheDocument();
		});

		fireEvent.keyDown(window, { key: "Escape" });
		expect(window.asterisk.overlay.hide).toHaveBeenCalled();
	});
});
