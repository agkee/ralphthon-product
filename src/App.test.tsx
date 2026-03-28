import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";

beforeEach(() => {
	Object.defineProperty(window, "asterisk", {
		value: {
			overlay: { show: vi.fn(), hide: vi.fn(), onOpened: vi.fn(() => vi.fn()) },
			contexts: {
				getAll: vi.fn().mockResolvedValue([]),
				create: vi.fn().mockResolvedValue({
					id: 1,
					number: 1,
					title: "Untitled",
					summary: "",
					status: "interviewing",
				}),
				update: vi.fn().mockResolvedValue({}),
			},
			interview: {
				getMessages: vi.fn().mockResolvedValue([]),
				addMessage: vi.fn().mockResolvedValue(undefined),
				getNextQuestion: vi.fn().mockResolvedValue("Follow-up"),
				synthesize: vi.fn().mockResolvedValue({
					title: "Test Context",
					how_asterisk_writes_for_you: "Test summary",
					summary: "Test",
					full_context_block: "Test block",
					dimensions_json: "{}",
					key_signals_json: "{}",
				}),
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
		},
		writable: true,
		configurable: true,
	});
	window.location.hash = "";
});

describe("App", () => {
	it("renders Context Studio when onboarding complete", async () => {
		render(<App />);
		await waitFor(() => {
			expect(screen.getByText("Asterisk*")).toBeInTheDocument();
		});
	});

	it("renders onboarding when not complete", async () => {
		window.asterisk.onboarding.isComplete = vi.fn().mockResolvedValue(false);
		render(<App />);
		await waitFor(() => {
			expect(screen.getByText("Welcome to Asterisk")).toBeInTheDocument();
		});
	});
});
