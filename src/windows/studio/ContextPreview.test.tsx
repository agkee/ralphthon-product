import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ContextPreview } from "./ContextPreview";

const mockOnSave = vi.fn();
const mockGetById = vi.fn();

const MOCK_CONTEXT = {
	id: 1,
	number: 1,
	title: "Founder · AI Infrastructure",
	how_asterisk_writes_for_you:
		"You lead with technical specificity and connect everything back to the infrastructure problem you are solving.",
	summary: "A technical founder building AI infrastructure.",
	full_context_block:
		"You are a technical founder building AI infrastructure. You communicate with precision and directness.\n\nYour writing balances technical depth with accessibility.",
	dimensions_json: JSON.stringify({
		text: "Technical depth without jargon\n\nFounder-mode directness that respects the reader",
	}),
	key_signals_json: JSON.stringify({
		text: "- Pattern: Leads with the problem, not the solution\n- Priority: Technical credibility over polish\n- Voice: Direct, specific, no filler",
	}),
	status: "complete" as const,
	created_at: "2024-01-01",
	updated_at: "2024-01-01",
};

beforeEach(() => {
	vi.resetAllMocks();
	vi.useFakeTimers();
	mockGetById.mockResolvedValue(MOCK_CONTEXT);
	mockOnSave.mockClear();

	Object.defineProperty(window, "asterisk", {
		value: {
			overlay: { show: vi.fn(), hide: vi.fn() },
			contexts: {
				getAll: vi.fn().mockResolvedValue([]),
				getById: mockGetById,
				create: vi.fn(),
				update: vi.fn(),
			},
			onboarding: {
				isComplete: vi.fn().mockResolvedValue(true),
				complete: vi.fn(),
			},
			apiKey: {
				get: vi.fn().mockResolvedValue(null),
				set: vi.fn(),
				validate: vi.fn(),
			},
			accessibility: {
				check: vi.fn().mockResolvedValue(false),
				request: vi.fn(),
			},
			interview: {
				getMessages: vi.fn().mockResolvedValue([]),
				addMessage: vi.fn(),
				getNextQuestion: vi.fn(),
				synthesize: vi.fn().mockResolvedValue({}),
			},
		},
		writable: true,
		configurable: true,
	});
});

afterEach(() => {
	vi.useRealTimers();
});

// Helper: advance through progressive disclosure stages one at a time.
// Each stage needs a separate act() so React flushes state before the next timer fires.
async function advanceToStage(target: number) {
	// Stage 1→2: 1800ms, Stage 2→3: 1400ms, Stage 3→4: 1400ms
	const deltas = [0, 0, 1900, 1500, 1500];
	for (let s = 2; s <= target; s++) {
		await act(async () => {
			vi.advanceTimersByTime(deltas[s]);
		});
	}
}

describe("ContextPreview", () => {
	it("loads context by ID on mount", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});
		expect(mockGetById).toHaveBeenCalledWith(1);
	});

	it("shows title and context number after load", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});
		expect(screen.getByText("*1")).toBeInTheDocument();
		expect(screen.getByText("Founder · AI Infrastructure")).toBeInTheDocument();
	});

	it("shows 'How Asterisk* writes for you' section first", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});
		expect(screen.getByTestId("preview-writes-for-you")).toBeInTheDocument();
		expect(
			screen.getByText(/You lead with technical specificity/),
		).toBeInTheDocument();
	});

	it("reveals dimensions after delay (stage 2)", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});
		expect(screen.queryByTestId("preview-dimensions")).not.toBeInTheDocument();

		await advanceToStage(2);

		expect(screen.getByTestId("preview-dimensions")).toBeInTheDocument();
		expect(
			screen.getByText("Technical depth without jargon"),
		).toBeInTheDocument();
	});

	it("reveals full context block after delay (stage 3)", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});
		expect(
			screen.queryByTestId("preview-context-block"),
		).not.toBeInTheDocument();

		await advanceToStage(3);

		expect(screen.getByTestId("preview-context-block")).toBeInTheDocument();
	});

	it("reveals Save CTA after all sections disclosed (stage 4)", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});
		expect(screen.queryByTestId("preview-save-cta")).not.toBeInTheDocument();

		await advanceToStage(4);

		expect(screen.getByTestId("preview-save-cta")).toBeInTheDocument();
		expect(screen.getByText("Save this *")).toBeInTheDocument();
	});

	it("calls onSave when Save button is clicked", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});

		await advanceToStage(4);

		const saveButton = screen.getByText("Save this *");
		await act(async () => {
			saveButton.click();
		});

		expect(mockOnSave).toHaveBeenCalledOnce();
	});

	it("progressive disclosure reveals sections in order", async () => {
		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});

		// Stage 1: writes-for-you visible, dimensions not
		expect(screen.getByTestId("preview-writes-for-you")).toBeInTheDocument();
		expect(screen.queryByTestId("preview-dimensions")).not.toBeInTheDocument();
		expect(
			screen.queryByTestId("preview-context-block"),
		).not.toBeInTheDocument();
		expect(screen.queryByTestId("preview-save-cta")).not.toBeInTheDocument();

		// Stage 2: dimensions appear
		await advanceToStage(2);
		expect(screen.getByTestId("preview-dimensions")).toBeInTheDocument();
		expect(
			screen.queryByTestId("preview-context-block"),
		).not.toBeInTheDocument();

		// Stage 3: context block appears
		await act(async () => {
			vi.advanceTimersByTime(1500);
		});
		expect(screen.getByTestId("preview-context-block")).toBeInTheDocument();
		expect(screen.queryByTestId("preview-save-cta")).not.toBeInTheDocument();

		// Stage 4: save CTA appears
		await act(async () => {
			vi.advanceTimersByTime(1500);
		});
		expect(screen.getByTestId("preview-save-cta")).toBeInTheDocument();
	});

	it("handles context with missing optional fields", async () => {
		mockGetById.mockResolvedValue({
			...MOCK_CONTEXT,
			how_asterisk_writes_for_you: null,
			dimensions_json: null,
			key_signals_json: null,
		});

		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});

		// Should still show title
		expect(screen.getByText("Founder · AI Infrastructure")).toBeInTheDocument();

		// No writes-for-you or dimensions sections
		expect(
			screen.queryByTestId("preview-writes-for-you"),
		).not.toBeInTheDocument();

		// Advance through all stages
		await advanceToStage(4);

		expect(screen.getByTestId("preview-save-cta")).toBeInTheDocument();
	});

	it("handles malformed JSON in dimensions gracefully", async () => {
		mockGetById.mockResolvedValue({
			...MOCK_CONTEXT,
			dimensions_json: "not valid json",
		});

		await act(async () => {
			render(<ContextPreview contextId={1} onSave={mockOnSave} />);
		});

		await advanceToStage(4);

		// Should not crash, dimensions section should not appear
		expect(screen.queryByTestId("preview-dimensions")).not.toBeInTheDocument();
		// But save CTA should still work
		expect(screen.getByTestId("preview-save-cta")).toBeInTheDocument();
	});
});
