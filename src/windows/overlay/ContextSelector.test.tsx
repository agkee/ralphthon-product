import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { type ContextItem, ContextSelector } from "./ContextSelector";

const contexts: ContextItem[] = [
	{ id: 1, number: 1, title: "Startup Voice", summary: "How I pitch" },
	{ id: 2, number: 2, title: "Pro Tone", summary: "Business writing" },
	{ id: 3, number: 3, title: "Travel Blog", summary: "" },
];

describe("ContextSelector", () => {
	it("renders numbered list with titles and summaries", () => {
		render(
			<ContextSelector
				contexts={contexts}
				onSelect={vi.fn()}
				onDismiss={vi.fn()}
			/>,
		);
		expect(screen.getByText("*1")).toBeInTheDocument();
		expect(screen.getByText("Startup Voice")).toBeInTheDocument();
		expect(screen.getByText("How I pitch")).toBeInTheDocument();
		expect(screen.getByText("*2")).toBeInTheDocument();
		expect(screen.getByText("Pro Tone")).toBeInTheDocument();
		expect(screen.getByText("*3")).toBeInTheDocument();
		expect(screen.getByText("Travel Blog")).toBeInTheDocument();
	});

	it("calls onSelect when clicking a context", () => {
		const onSelect = vi.fn();
		render(
			<ContextSelector
				contexts={contexts}
				onSelect={onSelect}
				onDismiss={vi.fn()}
			/>,
		);
		fireEvent.click(screen.getByText("Startup Voice"));
		expect(onSelect).toHaveBeenCalledWith(contexts[0]);
	});

	it("selects context via number key", () => {
		const onSelect = vi.fn();
		render(
			<ContextSelector
				contexts={contexts}
				onSelect={onSelect}
				onDismiss={vi.fn()}
			/>,
		);
		fireEvent.keyDown(window, { key: "2" });
		expect(onSelect).toHaveBeenCalledWith(contexts[1]);
	});

	it("dismisses on Escape key", () => {
		const onDismiss = vi.fn();
		render(
			<ContextSelector
				contexts={contexts}
				onSelect={vi.fn()}
				onDismiss={onDismiss}
			/>,
		);
		fireEvent.keyDown(window, { key: "Escape" });
		expect(onDismiss).toHaveBeenCalled();
	});

	it("ignores number keys with no matching context", () => {
		const onSelect = vi.fn();
		render(
			<ContextSelector
				contexts={contexts}
				onSelect={onSelect}
				onDismiss={vi.fn()}
			/>,
		);
		fireEvent.keyDown(window, { key: "9" });
		expect(onSelect).not.toHaveBeenCalled();
	});

	it("shows empty state when no contexts", () => {
		render(
			<ContextSelector contexts={[]} onSelect={vi.fn()} onDismiss={vi.fn()} />,
		);
		expect(screen.getByText("No contexts yet")).toBeInTheDocument();
		expect(
			screen.getByText("Create one in Context Studio"),
		).toBeInTheDocument();
	});
});
