import { useEffect, useState } from "react";
import { OverlayRoot } from "./windows/overlay/OverlayRoot";
import { ContextList } from "./windows/studio/ContextList";
import { ContextPreview } from "./windows/studio/ContextPreview";
import { InterviewChat } from "./windows/studio/InterviewChat";
import { Onboarding } from "./windows/studio/Onboarding";
import { Settings } from "./windows/studio/Settings";

type StudioView =
	| { screen: "list" }
	| { screen: "interview"; contextId: number }
	| { screen: "synthesizing"; contextId: number }
	| { screen: "preview"; contextId: number }
	| { screen: "synthesis-error"; contextId: number; error: string }
	| { screen: "settings" };

function App() {
	const isOverlay = window.location.hash === "#/overlay";

	if (isOverlay) {
		return <OverlayRoot />;
	}

	return <StudioRouter />;
}

function StudioRouter() {
	const [onboardingComplete, setOnboardingComplete] = useState<boolean | null>(
		null,
	);
	const [view, setView] = useState<StudioView>({ screen: "list" });

	useEffect(() => {
		window.asterisk.onboarding.isComplete().then(setOnboardingComplete);
	}, []);

	// Loading state while checking onboarding
	if (onboardingComplete === null) return null;

	if (!onboardingComplete) {
		return (
			<Onboarding
				onComplete={() => {
					setOnboardingComplete(true);
					// After onboarding, start the first interview
					handleNewContext();
				}}
			/>
		);
	}

	async function handleNewContext() {
		const ctx = await window.asterisk.contexts.create();
		setView({ screen: "interview", contextId: ctx.id });
	}

	async function handleInterviewComplete(contextId: number) {
		setView({ screen: "synthesizing", contextId });
		try {
			await window.asterisk.interview.synthesize(contextId);
			setView({ screen: "preview", contextId });
		} catch (err) {
			console.error("Synthesis failed:", err);
			const message =
				err instanceof Error ? err.message : "Unknown synthesis error";
			setView({ screen: "synthesis-error", contextId, error: message });
		}
	}

	if (view.screen === "synthesis-error") {
		return (
			<div
				className="flex flex-col items-center justify-center"
				style={{
					background: "var(--color-bg)",
					minHeight: "100dvh",
				}}
			>
				<div className="flex flex-col items-center gap-6 max-w-sm px-6">
					<p
						className="text-sm font-medium"
						style={{ color: "var(--color-text-primary)" }}
					>
						Synthesis failed
					</p>
					<p
						className="text-xs text-center"
						style={{ color: "var(--color-text-secondary)" }}
					>
						{view.error}
					</p>
					<div className="flex gap-3">
						<button
							type="button"
							className="px-4 py-2 text-sm rounded-lg"
							style={{
								background: "var(--color-accent)",
								color: "var(--color-bg)",
							}}
							onClick={() => handleInterviewComplete(view.contextId)}
						>
							Retry
						</button>
						<button
							type="button"
							className="px-4 py-2 text-sm rounded-lg"
							style={{
								border: "1px solid var(--color-border)",
								color: "var(--color-text-secondary)",
							}}
							onClick={() => setView({ screen: "list" })}
						>
							Back to list
						</button>
					</div>
				</div>
			</div>
		);
	}

	if (view.screen === "synthesizing") {
		return (
			<div
				className="flex flex-col items-center justify-center"
				style={{
					background: "var(--color-bg)",
					minHeight: "100dvh",
				}}
			>
				<div className="flex flex-col items-center gap-4">
					<div className="flex gap-1.5">
						{[0, 1, 2].map((dot) => (
							<span
								key={dot}
								className="block w-2 h-2 rounded-full animate-pulse"
								style={{
									background: "var(--color-text-secondary)",
									animationDelay: `${dot * 200}ms`,
								}}
							/>
						))}
					</div>
					<p
						className="text-sm font-medium"
						style={{ color: "var(--color-text-secondary)" }}
					>
						Synthesizing your context...
					</p>
				</div>
			</div>
		);
	}

	if (view.screen === "preview") {
		return (
			<ContextPreview
				contextId={view.contextId}
				onSave={() => setView({ screen: "list" })}
			/>
		);
	}

	if (view.screen === "interview") {
		return (
			<InterviewChat
				contextId={view.contextId}
				onComplete={() => handleInterviewComplete(view.contextId)}
			/>
		);
	}

	if (view.screen === "settings") {
		return <Settings onBack={() => setView({ screen: "list" })} />;
	}

	return (
		<ContextList
			onNewContext={handleNewContext}
			onOpenSettings={() => setView({ screen: "settings" })}
			onSelectContext={(id) => setView({ screen: "preview", contextId: id })}
		/>
	);
}

export default App;
