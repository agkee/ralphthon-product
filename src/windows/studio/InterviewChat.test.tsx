import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { InterviewChat } from "./InterviewChat";

const mockGetMessages = vi.fn();
const mockAddMessage = vi.fn();
const mockGetNextQuestion = vi.fn();
const mockOnComplete = vi.fn();

beforeEach(() => {
	vi.resetAllMocks();
	mockGetMessages.mockResolvedValue([]);
	mockAddMessage.mockResolvedValue(undefined);
	mockGetNextQuestion.mockResolvedValue(
		"Tell me more about that. What specific aspects are most important to you?",
	);

	Object.defineProperty(window, "asterisk", {
		value: {
			overlay: { show: vi.fn(), hide: vi.fn() },
			contexts: {
				getAll: vi.fn().mockResolvedValue([]),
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
				getMessages: mockGetMessages,
				addMessage: mockAddMessage,
				getNextQuestion: mockGetNextQuestion,
				synthesize: vi.fn().mockResolvedValue({}),
			},
		},
		writable: true,
		configurable: true,
	});
});

describe("InterviewChat", () => {
	it("renders opening question on mount", async () => {
		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);
		expect(screen.getByText("What are you working on?")).toBeInTheDocument();
	});

	it("renders example chips", async () => {
		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);
		expect(screen.getByText("How I talk about my startup")).toBeInTheDocument();
		expect(screen.getByText("My travel writing voice")).toBeInTheDocument();
		expect(screen.getByText("A project I'm leading")).toBeInTheDocument();
		expect(screen.getByText("My professional tone")).toBeInTheDocument();
	});

	it("clicking a chip populates input", async () => {
		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);
		fireEvent.click(screen.getByText("My travel writing voice"));
		const textarea = screen.getByPlaceholderText(
			"Describe what you're working on...",
		);
		expect(textarea).toHaveValue("My travel writing voice");
	});

	it("submits user message and shows AI response", async () => {
		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);

		const textarea = screen.getByPlaceholderText(
			"Describe what you're working on...",
		);
		fireEvent.change(textarea, {
			target: { value: "I'm building an AI startup" },
		});
		fireEvent.keyDown(textarea, { key: "Enter" });

		// User message appears
		await waitFor(() => {
			expect(
				screen.getByText("I'm building an AI startup"),
			).toBeInTheDocument();
		});

		// AI response appears
		await waitFor(() => {
			expect(
				screen.getByText(
					"Tell me more about that. What specific aspects are most important to you?",
				),
			).toBeInTheDocument();
		});

		// Message was persisted
		expect(mockAddMessage).toHaveBeenCalledWith(1, {
			role: "user",
			content: "I'm building an AI startup",
			stepIndex: 0,
		});
	});

	it("shows typing indicator during loading", async () => {
		// Make getNextQuestion hang
		mockGetNextQuestion.mockReturnValue(new Promise(() => {}));

		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);

		const textarea = screen.getByPlaceholderText(
			"Describe what you're working on...",
		);
		fireEvent.change(textarea, { target: { value: "Test answer" } });
		fireEvent.keyDown(textarea, { key: "Enter" });

		await waitFor(() => {
			expect(screen.getByTestId("typing-indicator")).toBeInTheDocument();
		});
	});

	it("disables input during loading", async () => {
		mockGetNextQuestion.mockReturnValue(new Promise(() => {}));

		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);

		const textarea = screen.getByPlaceholderText(
			"Describe what you're working on...",
		);
		fireEvent.change(textarea, { target: { value: "Test" } });
		fireEvent.keyDown(textarea, { key: "Enter" });

		await waitFor(() => {
			expect(textarea).toBeDisabled();
		});
	});

	it("renders messages in order when resuming", async () => {
		mockGetMessages.mockResolvedValue([
			{ role: "user", content: "My startup", stepIndex: 0 },
			{ role: "assistant", content: "Tell me more", stepIndex: 1 },
		]);

		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);

		await waitFor(() => {
			expect(screen.getByText("My startup")).toBeInTheDocument();
			expect(screen.getByText("Tell me more")).toBeInTheDocument();
		});
	});

	it("shows progress counter", async () => {
		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);
		expect(screen.getByText("0 of 6")).toBeInTheDocument();
	});

	it("calls onComplete after 6th user answer", async () => {
		// Simulate 5 previous exchanges (5 user + 5 assistant messages)
		const existingMessages = [];
		for (let i = 0; i < 5; i++) {
			existingMessages.push({
				role: "user" as const,
				content: `Answer ${i + 1}`,
				stepIndex: i * 2,
			});
			existingMessages.push({
				role: "assistant" as const,
				content: `Question ${i + 2}`,
				stepIndex: i * 2 + 1,
			});
		}
		mockGetMessages.mockResolvedValue(existingMessages);

		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);

		await waitFor(() => {
			expect(screen.getByText("Answer 1")).toBeInTheDocument();
		});

		// Submit 6th answer
		const textarea = screen.getByPlaceholderText("Continue...");
		fireEvent.change(textarea, { target: { value: "Final answer" } });
		fireEvent.keyDown(textarea, { key: "Enter" });

		await waitFor(() => {
			expect(mockOnComplete).toHaveBeenCalled();
		});
	});

	it("does not submit empty input", async () => {
		render(<InterviewChat contextId={1} onComplete={mockOnComplete} />);

		const textarea = screen.getByPlaceholderText(
			"Describe what you're working on...",
		);
		fireEvent.keyDown(textarea, { key: "Enter" });

		expect(mockAddMessage).not.toHaveBeenCalled();
	});
});
