import { useCallback, useEffect, useState } from "react";
import { type ContextItem, ContextSelector } from "./ContextSelector";
import { PromptInput } from "./PromptInput";

export type OverlayPhase =
	| { step: "selecting" }
	| { step: "prompting"; context: ContextItem }
	| { step: "confirmed"; context: ContextItem; method: string };

export function OverlayRoot() {
	const [contexts, setContexts] = useState<ContextItem[]>([]);
	const [phase, setPhase] = useState<OverlayPhase>({ step: "selecting" });

	const loadContexts = useCallback(() => {
		window.asterisk.contexts.getAll().then((all) => {
			setContexts(
				all
					.filter((c) => c.status === "complete")
					.map((c) => ({
						id: c.id,
						number: c.number,
						title: c.title,
						summary: c.summary,
					})),
			);
		});
	}, []);

	// Load contexts on mount
	useEffect(() => {
		loadContexts();
	}, [loadContexts]);

	// Refresh contexts and reset phase each time the overlay is opened
	useEffect(() => {
		const unsubscribe = window.asterisk.overlay.onOpened(() => {
			setPhase({ step: "selecting" });
			loadContexts();
		});
		return unsubscribe;
	}, [loadContexts]);

	const handleDismiss = useCallback(() => {
		setPhase({ step: "selecting" });
		window.asterisk.overlay.hide();
	}, []);

	const handleSelect = useCallback((ctx: ContextItem) => {
		setPhase({ step: "prompting", context: ctx });
	}, []);

	const handleInjected = useCallback(
		(context: ContextItem, method: string) => {
			setPhase({ step: "confirmed", context, method });
			// Re-show overlay for post-insertion confirmation
			window.asterisk.overlay.show();
		},
		[],
	);

	const handleBack = useCallback(() => {
		setPhase({ step: "selecting" });
	}, []);

	// Escape dismisses from confirmed phase
	useEffect(() => {
		if (phase.step !== "confirmed") return;
		const handler = (e: KeyboardEvent) => {
			if (e.key === "Escape") handleDismiss();
		};
		window.addEventListener("keydown", handler);
		return () => window.removeEventListener("keydown", handler);
	}, [phase.step, handleDismiss]);

	return (
		<div
			className="flex items-start justify-center pt-2"
			style={
				{ height: "100vh", WebkitAppRegion: "no-drag" } as React.CSSProperties
			}
		>
			<div
				className="rounded-2xl overflow-hidden w-80"
				style={{
					background: "var(--color-bg)",
					border: "1px solid var(--color-border)",
					boxShadow: "var(--shadow-overlay)",
				}}
			>
				{/* Header */}
				<div
					className="px-4 pt-3 pb-2 flex items-center gap-2"
					style={{ borderBottom: "1px solid var(--color-border)" }}
				>
					<span
						className="text-xs font-semibold tracking-wide uppercase"
						style={{ color: "var(--color-text-secondary)" }}
					>
						Quick Invoke
					</span>
				</div>

				{/* Content */}
				<div className="px-1.5 py-1.5">
					{phase.step === "selecting" && (
						<ContextSelector
							contexts={contexts}
							onSelect={handleSelect}
							onDismiss={handleDismiss}
						/>
					)}
					{phase.step === "prompting" && (
						<PromptInput
							context={phase.context}
							onDismiss={handleDismiss}
							onInjected={(method) =>
								handleInjected(phase.context, method)
							}
						/>
					)}
					{phase.step === "confirmed" && (
						<div className="px-3 py-3">
							<p
								className="text-xs mb-3"
								style={{ color: "var(--color-text-secondary)" }}
							>
								*{phase.context.number} {phase.context.title} —{" "}
								{phase.method === "clipboard-only"
									? "Copied to clipboard"
									: "Inserted at cursor"}
							</p>
							<div className="flex gap-2">
								<button
									type="button"
									onClick={handleBack}
									className="flex-1 text-xs rounded-lg px-3 py-1.5"
									style={{
										background: "var(--color-bg-secondary)",
										color: "var(--color-text-secondary)",
										border: "1px solid var(--color-border)",
									}}
								>
									Back
								</button>
								<button
									type="button"
									onClick={handleDismiss}
									className="flex-1 text-xs rounded-lg px-3 py-1.5"
									style={{
										background: "var(--color-accent)",
										color: "var(--color-bg)",
									}}
								>
									Done
								</button>
							</div>
						</div>
					)}
				</div>
			</div>
		</div>
	);
}
