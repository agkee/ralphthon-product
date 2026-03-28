import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Onboarding } from "./Onboarding";

const mockValidate = vi.fn();
const mockSetKey = vi.fn();
const mockComplete = vi.fn();
const mockAccessibilityRequest = vi.fn();

beforeEach(() => {
	vi.resetAllMocks();
	mockSetKey.mockResolvedValue(undefined);
	mockComplete.mockResolvedValue(undefined);

	Object.defineProperty(window, "asterisk", {
		value: {
			overlay: { show: vi.fn(), hide: vi.fn() },
			contexts: { getAll: vi.fn().mockResolvedValue([]) },
			onboarding: {
				isComplete: vi.fn().mockResolvedValue(false),
				complete: mockComplete,
			},
			apiKey: {
				get: vi.fn().mockResolvedValue(null),
				set: mockSetKey,
				validate: mockValidate,
			},
			accessibility: {
				check: vi.fn().mockResolvedValue(false),
				request: mockAccessibilityRequest,
			},
		},
		writable: true,
		configurable: true,
	});
});

describe("Onboarding", () => {
	it("shows welcome step initially", () => {
		render(<Onboarding onComplete={vi.fn()} />);
		expect(screen.getByText("Welcome to Asterisk")).toBeInTheDocument();
		expect(screen.getByText("Get started")).toBeInTheDocument();
	});

	it("advances from welcome to API key step", () => {
		render(<Onboarding onComplete={vi.fn()} />);
		fireEvent.click(screen.getByText("Get started"));
		expect(screen.getByText("Connect to OpenAI")).toBeInTheDocument();
		expect(screen.getByPlaceholderText("sk-...")).toBeInTheDocument();
	});

	it("shows error for empty API key", async () => {
		render(<Onboarding onComplete={vi.fn()} />);
		fireEvent.click(screen.getByText("Get started"));
		fireEvent.click(screen.getByText("Continue"));
		expect(screen.getByText("Please enter your API key")).toBeInTheDocument();
	});

	it("validates API key and advances to accessibility step", async () => {
		mockValidate.mockResolvedValue({ valid: true });
		render(<Onboarding onComplete={vi.fn()} />);

		fireEvent.click(screen.getByText("Get started"));
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "sk-test123" },
		});
		fireEvent.click(screen.getByText("Continue"));

		await waitFor(() => {
			expect(screen.getByText("Accessibility Permission")).toBeInTheDocument();
		});
		expect(mockValidate).toHaveBeenCalledWith("sk-test123");
		expect(mockSetKey).toHaveBeenCalledWith("sk-test123");
	});

	it("shows error for invalid API key", async () => {
		mockValidate.mockResolvedValue({ valid: false, error: "Invalid API key" });
		render(<Onboarding onComplete={vi.fn()} />);

		fireEvent.click(screen.getByText("Get started"));
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "bad-key" },
		});
		fireEvent.click(screen.getByText("Continue"));

		await waitFor(() => {
			expect(screen.getByText("Invalid API key")).toBeInTheDocument();
		});
	});

	it("shows validating state during API check", async () => {
		let resolveValidate: ((v: { valid: boolean }) => void) | undefined;
		mockValidate.mockReturnValue(
			new Promise((resolve) => {
				resolveValidate = resolve;
			}),
		);

		render(<Onboarding onComplete={vi.fn()} />);
		fireEvent.click(screen.getByText("Get started"));
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "sk-test" },
		});
		fireEvent.click(screen.getByText("Continue"));

		expect(screen.getByText("Validating...")).toBeInTheDocument();

		if (resolveValidate) resolveValidate({ valid: true });
		await waitFor(() => {
			expect(screen.getByText("Accessibility Permission")).toBeInTheDocument();
		});
	});

	it("requests accessibility and shows granted state", async () => {
		mockValidate.mockResolvedValue({ valid: true });
		mockAccessibilityRequest.mockResolvedValue(true);

		render(<Onboarding onComplete={vi.fn()} />);
		fireEvent.click(screen.getByText("Get started"));
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "sk-test" },
		});
		fireEvent.click(screen.getByText("Continue"));

		await waitFor(() => {
			expect(
				screen.getByText("Open Accessibility Settings"),
			).toBeInTheDocument();
		});

		fireEvent.click(screen.getByText("Open Accessibility Settings"));

		await waitFor(() => {
			expect(screen.getByText("Permission granted")).toBeInTheDocument();
		});
		expect(screen.getByText("Create your first *")).toBeInTheDocument();
	});

	it("allows skipping accessibility", async () => {
		mockValidate.mockResolvedValue({ valid: true });
		const onComplete = vi.fn();

		render(<Onboarding onComplete={onComplete} />);
		fireEvent.click(screen.getByText("Get started"));
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "sk-test" },
		});
		fireEvent.click(screen.getByText("Continue"));

		await waitFor(() => {
			expect(screen.getByText("Skip for now")).toBeInTheDocument();
		});

		fireEvent.click(screen.getByText("Skip for now"));

		await waitFor(() => {
			expect(mockComplete).toHaveBeenCalled();
			expect(onComplete).toHaveBeenCalled();
		});
	});

	it("completes onboarding flow end-to-end", async () => {
		mockValidate.mockResolvedValue({ valid: true });
		mockAccessibilityRequest.mockResolvedValue(true);
		const onComplete = vi.fn();

		render(<Onboarding onComplete={onComplete} />);

		// Welcome
		fireEvent.click(screen.getByText("Get started"));

		// API Key
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "sk-live-test" },
		});
		fireEvent.click(screen.getByText("Continue"));

		// Accessibility
		await waitFor(() => {
			expect(
				screen.getByText("Open Accessibility Settings"),
			).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Open Accessibility Settings"));

		await waitFor(() => {
			expect(screen.getByText("Create your first *")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Create your first *"));

		await waitFor(() => {
			expect(mockComplete).toHaveBeenCalled();
			expect(onComplete).toHaveBeenCalled();
		});
	});

	it("shows step indicators", () => {
		render(<Onboarding onComplete={vi.fn()} />);
		// Three dot indicators
		const dots = document.querySelectorAll(".rounded-full");
		expect(dots.length).toBe(3);
	});

	it("submits API key on Enter", async () => {
		mockValidate.mockResolvedValue({ valid: true });
		render(<Onboarding onComplete={vi.fn()} />);

		fireEvent.click(screen.getByText("Get started"));
		const input = screen.getByPlaceholderText("sk-...");
		fireEvent.change(input, { target: { value: "sk-test-enter" } });
		fireEvent.keyDown(input, { key: "Enter" });

		await waitFor(() => {
			expect(mockValidate).toHaveBeenCalledWith("sk-test-enter");
		});
	});
});
