import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PromptInput } from "./PromptInput";

const mockContext = {
	id: 1,
	number: 1,
	title: "Startup Voice",
	summary: "How I pitch my startup",
};

let chunkCallback: ((chunk: string) => void) | null = null;
let doneCallback: (() => void) | null = null;
let errorCallback: ((error: string) => void) | null = null;

beforeEach(() => {
	chunkCallback = null;
	doneCallback = null;
	errorCallback = null;

	Object.defineProperty(window, "asterisk", {
		value: {
			overlay: {
				show: vi.fn(),
				hide: vi.fn(),
				onOpened: vi.fn(() => vi.fn()),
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
				onGenerateError: vi.fn((cb: (error: string) => void) => {
					errorCallback = cb;
					return vi.fn();
				}),
			},
			contexts: {
				getAll: vi.fn().mockResolvedValue([]),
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

describe("PromptInput", () => {
	it("renders context label and input field", () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		expect(screen.getByText("*1 Startup Voice")).toBeInTheDocument();
		expect(
			screen.getByPlaceholderText("What's this * for?"),
		).toBeInTheDocument();
	});

	it("auto-focuses the input on mount", async () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		await waitFor(() => {
			expect(screen.getByPlaceholderText("What's this * for?")).toHaveFocus();
		});
	});

	it("submits on Enter and calls generate", async () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "Write a cold email" } });
		fireEvent.keyDown(input, { key: "Enter" });

		expect(window.asterisk.overlay.generate).toHaveBeenCalledWith(
			1,
			"Write a cold email",
		);
	});

	it("does not submit empty prompt", () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.keyDown(input, { key: "Enter" });

		expect(window.asterisk.overlay.generate).not.toHaveBeenCalled();
	});

	it("shows generating state with streaming text", async () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "Write something" } });
		fireEvent.keyDown(input, { key: "Enter" });

		// Should show generating indicator
		await waitFor(() => {
			expect(screen.getByText("Generating...")).toBeInTheDocument();
		});

		// Simulate streaming chunks
		if (chunkCallback) {
			chunkCallback("Hello ");
			chunkCallback("world!");
		}

		await waitFor(() => {
			expect(screen.getByText("Hello world!")).toBeInTheDocument();
		});
	});

	it("triggers text injection when generation completes", async () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		await waitFor(() => {
			expect(screen.getByText("Generating...")).toBeInTheDocument();
		});

		if (chunkCallback) chunkCallback("Result text");
		if (doneCallback) doneCallback();

		// After done, should transition to injecting and call injectText
		await waitFor(() => {
			expect(window.asterisk.overlay.injectText).toHaveBeenCalledWith(
				"Result text",
			);
		});
	});

	it("calls onInjected callback after successful injection", async () => {
		const onInjected = vi.fn();
		render(
			<PromptInput
				context={mockContext}
				onDismiss={vi.fn()}
				onInjected={onInjected}
			/>,
		);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		if (chunkCallback) chunkCallback("Result text");
		if (doneCallback) doneCallback();

		await waitFor(() => {
			expect(onInjected).toHaveBeenCalledWith("paste-simulation");
		});
	});

	it("shows clipboard fallback message when paste simulation unavailable", async () => {
		(window.asterisk.overlay.injectText as ReturnType<typeof vi.fn>).mockResolvedValue({
			success: true,
			method: "clipboard-only",
			error: "Accessibility permission not granted",
		});

		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		if (chunkCallback) chunkCallback("Result text");
		if (doneCallback) doneCallback();

		await waitFor(() => {
			expect(
				screen.getByText(/Text copied to clipboard/),
			).toBeInTheDocument();
		});
	});

	it("shows error state on generation failure", async () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		if (errorCallback) errorCallback("API rate limit exceeded");

		await waitFor(() => {
			expect(screen.getByText("API rate limit exceeded")).toBeInTheDocument();
		});
	});

	it("dismisses on Escape and cancels active generation", async () => {
		const onDismiss = vi.fn();
		render(<PromptInput context={mockContext} onDismiss={onDismiss} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		await waitFor(() => {
			expect(screen.getByText("Generating...")).toBeInTheDocument();
		});

		// Escape during generation — global handler should cancel and dismiss
		fireEvent.keyDown(window, { key: "Escape" });

		expect(window.asterisk.overlay.cancelGeneration).toHaveBeenCalled();
		expect(onDismiss).toHaveBeenCalled();
	});

	it("does not submit when already generating", async () => {
		render(<PromptInput context={mockContext} onDismiss={vi.fn()} />);

		const input = screen.getByPlaceholderText("What's this * for?");
		fireEvent.change(input, { target: { value: "prompt" } });
		fireEvent.keyDown(input, { key: "Enter" });

		// Input is now hidden (generating state), so can't submit again
		expect(window.asterisk.overlay.generate).toHaveBeenCalledTimes(1);
	});
});
