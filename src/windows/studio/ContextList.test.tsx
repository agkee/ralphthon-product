import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ContextList } from "./ContextList";

const mockGetAll = vi.fn();

beforeEach(() => {
	vi.resetAllMocks();
	Object.defineProperty(window, "asterisk", {
		value: {
			overlay: { show: vi.fn(), hide: vi.fn() },
			contexts: { getAll: mockGetAll },
		},
		writable: true,
		configurable: true,
	});
});

describe("ContextList", () => {
	it("renders empty state when no contexts exist", async () => {
		mockGetAll.mockResolvedValue([]);
		render(<ContextList onNewContext={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("No contexts yet")).toBeInTheDocument();
		});
		expect(
			screen.getByText("Create your first * to get started"),
		).toBeInTheDocument();
	});

	it("renders numbered contexts", async () => {
		mockGetAll.mockResolvedValue([
			{
				id: 1,
				number: 1,
				title: "Founder Voice",
				summary: "How I pitch my startup",
				status: "complete",
			},
			{
				id: 2,
				number: 2,
				title: "Travel Writer",
				summary: "Authentic local experience reviews",
				status: "complete",
			},
		]);
		render(<ContextList onNewContext={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("Founder Voice")).toBeInTheDocument();
		});
		expect(screen.getByText("*1")).toBeInTheDocument();
		expect(screen.getByText("*2")).toBeInTheDocument();
		expect(screen.getByText("Travel Writer")).toBeInTheDocument();
		expect(screen.getByText("How I pitch my startup")).toBeInTheDocument();
	});

	it("shows status badge for non-complete contexts", async () => {
		mockGetAll.mockResolvedValue([
			{
				id: 1,
				number: 1,
				title: "In Progress",
				summary: "Being built",
				status: "interviewing",
			},
		]);
		render(<ContextList onNewContext={vi.fn()} />);
		await waitFor(() => {
			expect(screen.getByText("interviewing")).toBeInTheDocument();
		});
	});

	it("shows New * button", async () => {
		mockGetAll.mockResolvedValue([]);
		render(<ContextList onNewContext={vi.fn()} />);
		expect(screen.getByText("New *")).toBeInTheDocument();
	});

	it("shows Asterisk* header", async () => {
		mockGetAll.mockResolvedValue([]);
		render(<ContextList onNewContext={vi.fn()} />);
		expect(screen.getByText("Asterisk*")).toBeInTheDocument();
	});
});
