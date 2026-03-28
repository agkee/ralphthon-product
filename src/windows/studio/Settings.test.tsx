import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Settings } from "./Settings";

const mockGetKey = vi.fn();
const mockSetKey = vi.fn();
const mockValidate = vi.fn();

beforeEach(() => {
	vi.resetAllMocks();
	mockGetKey.mockResolvedValue("sk-test-abcdef123456");
	mockSetKey.mockResolvedValue(undefined);

	Object.defineProperty(window, "asterisk", {
		value: {
			apiKey: {
				get: mockGetKey,
				set: mockSetKey,
				validate: mockValidate,
			},
		},
		writable: true,
		configurable: true,
	});
});

describe("Settings", () => {
	it("shows Settings header with back button", async () => {
		render(<Settings onBack={vi.fn()} />);
		expect(screen.getByText("Settings")).toBeInTheDocument();
		expect(screen.getByLabelText("Back")).toBeInTheDocument();
	});

	it("calls onBack when back button is clicked", async () => {
		const onBack = vi.fn();
		render(<Settings onBack={onBack} />);
		fireEvent.click(screen.getByLabelText("Back"));
		expect(onBack).toHaveBeenCalledOnce();
	});

	it("shows obfuscated current API key", async () => {
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("sk-te...3456")).toBeInTheDocument();
		});
	});

	it("shows 'No key set' when no key exists", async () => {
		mockGetKey.mockResolvedValue(null);
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("No key set")).toBeInTheDocument();
		});
		expect(screen.getByText("Add key")).toBeInTheDocument();
	});

	it("shows Update button when key exists", async () => {
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
	});

	it("enters edit mode when Update is clicked", async () => {
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Update"));
		expect(screen.getByPlaceholderText("sk-...")).toBeInTheDocument();
		expect(screen.getByText("Save")).toBeInTheDocument();
		expect(screen.getByText("Cancel")).toBeInTheDocument();
	});

	it("shows error for empty key submission", async () => {
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Update"));
		fireEvent.click(screen.getByText("Save"));
		expect(screen.getByText("Please enter your API key")).toBeInTheDocument();
	});

	it("validates and saves a new key", async () => {
		mockValidate.mockResolvedValue({ valid: true });
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Update"));
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "sk-new-key-xyz789abcd" },
		});
		fireEvent.click(screen.getByText("Save"));

		await waitFor(() => {
			expect(mockValidate).toHaveBeenCalledWith("sk-new-key-xyz789abcd");
			expect(mockSetKey).toHaveBeenCalledWith("sk-new-key-xyz789abcd");
		});
		// Should exit edit mode and show obfuscated new key
		await waitFor(() => {
			expect(screen.getByText("sk-ne...abcd")).toBeInTheDocument();
		});
	});

	it("shows validation error for invalid key", async () => {
		mockValidate.mockResolvedValue({
			valid: false,
			error: "Invalid API key",
		});
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Update"));
		fireEvent.change(screen.getByPlaceholderText("sk-..."), {
			target: { value: "bad-key" },
		});
		fireEvent.click(screen.getByText("Save"));

		await waitFor(() => {
			expect(screen.getByText("Invalid API key")).toBeInTheDocument();
		});
		// Should remain in edit mode
		expect(screen.getByPlaceholderText("sk-...")).toBeInTheDocument();
	});

	it("cancels editing and returns to display mode", async () => {
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Update"));
		expect(screen.getByPlaceholderText("sk-...")).toBeInTheDocument();
		fireEvent.click(screen.getByText("Cancel"));
		// Should be back in display mode
		await waitFor(() => {
			expect(screen.getByText("sk-te...3456")).toBeInTheDocument();
		});
	});

	it("submits on Enter key", async () => {
		mockValidate.mockResolvedValue({ valid: true });
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Update"));
		const input = screen.getByPlaceholderText("sk-...");
		fireEvent.change(input, { target: { value: "sk-enter-key-test1234" } });
		fireEvent.keyDown(input, { key: "Enter" });

		await waitFor(() => {
			expect(mockValidate).toHaveBeenCalledWith("sk-enter-key-test1234");
		});
	});

	it("cancels editing on Escape key", async () => {
		render(<Settings onBack={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Update")).toBeInTheDocument();
		});
		fireEvent.click(screen.getByText("Update"));
		const input = screen.getByPlaceholderText("sk-...");
		fireEvent.keyDown(input, { key: "Escape" });
		// Should be back in display mode
		await waitFor(() => {
			expect(screen.getByText("sk-te...3456")).toBeInTheDocument();
		});
	});
});
