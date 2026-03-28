import { useCallback, useEffect, useRef, useState } from "react";
import type { ContextItem } from "./ContextSelector";

export type GenerationState =
	| { status: "idle" }
	| { status: "generating"; text: string }
	| { status: "done"; text: string }
	| { status: "injecting"; text: string }
	| { status: "injected"; text: string; method: string }
	| { status: "error"; message: string };

interface PromptInputProps {
	context: ContextItem;
	onDismiss: () => void;
	onInjected?: (method: string) => void;
}

export function PromptInput({ context, onDismiss, onInjected }: PromptInputProps) {
	const [prompt, setPrompt] = useState("");
	const [generation, setGeneration] = useState<GenerationState>({
		status: "idle",
	});
	const inputRef = useRef<HTMLInputElement>(null);
	const resultRef = useRef<HTMLDivElement>(null);

	// Auto-focus the input on mount
	useEffect(() => {
		// requestAnimationFrame ensures the DOM is painted before focusing
		const raf = requestAnimationFrame(() => {
			inputRef.current?.focus();
		});
		return () => cancelAnimationFrame(raf);
	}, []);

	// Global Escape handler for non-idle states (input is hidden during generation)
	useEffect(() => {
		if (generation.status === "idle") return;

		const handleEscape = (e: KeyboardEvent) => {
			if (e.key === "Escape") {
				if (generation.status === "generating") {
					window.asterisk.overlay.cancelGeneration();
				}
				onDismiss();
			}
		};

		window.addEventListener("keydown", handleEscape);
		return () => window.removeEventListener("keydown", handleEscape);
	}, [generation.status, onDismiss]);

	// Listen for streaming chunks
	useEffect(() => {
		const unsubChunk = window.asterisk.overlay.onGenerateChunk((chunk) => {
			setGeneration((prev) => {
				if (prev.status === "generating") {
					return { status: "generating", text: prev.text + chunk };
				}
				return prev;
			});
		});

		const unsubDone = window.asterisk.overlay.onGenerateDone(() => {
			setGeneration((prev) => {
				if (prev.status === "generating") {
					return { status: "done", text: prev.text };
				}
				return prev;
			});
		});

		const unsubError = window.asterisk.overlay.onGenerateError((error) => {
			setGeneration({ status: "error", message: error });
		});

		return () => {
			unsubChunk();
			unsubDone();
			unsubError();
		};
	}, []);

	// Auto-inject when generation completes
	useEffect(() => {
		if (generation.status !== "done") return;

		const text = generation.text;
		if (!text) return;

		setGeneration({ status: "injecting", text });
		window.asterisk.overlay.injectText(text).then((result) => {
			setGeneration({
				status: "injected",
				text,
				method: result.method,
			});
			// Notify parent for post-insertion confirmation
			onInjected?.(result.method);
		});
	}, [generation.status, generation.status === "done" ? generation.text : null, onInjected]);

	// Auto-scroll result area as text streams in
	useEffect(() => {
		if (
			generation.status === "generating" ||
			generation.status === "done"
		) {
			const el = resultRef.current;
			if (el?.scrollTo) {
				el.scrollTo(0, el.scrollHeight);
			}
		}
	}, [generation]);

	const handleSubmit = useCallback(() => {
		const trimmed = prompt.trim();
		if (!trimmed || generation.status === "generating") return;

		setGeneration({ status: "generating", text: "" });
		window.asterisk.overlay.generate(context.id, trimmed).catch((err) => {
			setGeneration({
				status: "error",
				message: err?.message || "Generation failed",
			});
		});
	}, [prompt, context.id, generation.status]);

	const handleKeyDown = useCallback(
		(e: React.KeyboardEvent) => {
			if (e.key === "Enter" && !e.shiftKey) {
				e.preventDefault();
				handleSubmit();
			} else if (e.key === "Escape") {
				if (generation.status === "generating") {
					window.asterisk.overlay.cancelGeneration();
				}
				onDismiss();
			}
		},
		[handleSubmit, onDismiss, generation.status],
	);

	const isGenerating = generation.status === "generating";

	return (
		<div className="px-3 py-3">
			{/* Context label */}
			<p
				className="text-xs mb-2"
				style={{ color: "var(--color-text-secondary)" }}
			>
				*{context.number} {context.title}
			</p>

			{/* Prompt input (hidden after generation starts) */}
			{generation.status === "idle" && (
				<input
					ref={inputRef}
					type="text"
					value={prompt}
					onChange={(e) => setPrompt(e.target.value)}
					onKeyDown={handleKeyDown}
					placeholder="What's this * for?"
					className="w-full text-sm rounded-lg px-3 py-2 outline-none"
					style={{
						background: "var(--color-bg-secondary)",
						color: "var(--color-text)",
						border: "1px solid var(--color-border)",
					}}
				/>
			)}

			{/* Generating indicator + streaming text */}
			{isGenerating && (
				<div>
					<div className="flex items-center gap-2 mb-2">
						<div
							className="w-1.5 h-1.5 rounded-full animate-pulse"
							style={{ background: "var(--color-accent)" }}
						/>
						<span
							className="text-xs"
							style={{ color: "var(--color-text-secondary)" }}
						>
							Generating...
						</span>
					</div>
					{generation.text && (
						<div
							ref={resultRef}
							className="text-sm leading-relaxed overflow-y-auto"
							style={{
								color: "var(--color-text)",
								maxHeight: "200px",
								whiteSpace: "pre-wrap",
							}}
						>
							{generation.text}
						</div>
					)}
				</div>
			)}

			{/* Injecting state — brief, overlay is about to hide */}
			{generation.status === "injecting" && (
				<div className="flex items-center gap-2">
					<div
						className="w-1.5 h-1.5 rounded-full animate-pulse"
						style={{ background: "var(--color-accent)" }}
					/>
					<span
						className="text-xs"
						style={{ color: "var(--color-text-secondary)" }}
					>
						Inserting at cursor...
					</span>
				</div>
			)}

			{/* Done/injected state — shown only for clipboard-only fallback */}
			{generation.status === "done" && (
				<div>
					<div
						ref={resultRef}
						className="text-sm leading-relaxed overflow-y-auto"
						style={{
							color: "var(--color-text)",
							maxHeight: "200px",
							whiteSpace: "pre-wrap",
						}}
					>
						{generation.text}
					</div>
				</div>
			)}

			{/* Clipboard-only fallback notification */}
			{generation.status === "injected" &&
				generation.method === "clipboard-only" && (
					<div>
						<p
							className="text-xs mb-1"
							style={{ color: "var(--color-text-secondary)" }}
						>
							Text copied to clipboard. Press Cmd+V to paste.
						</p>
					</div>
				)}

			{/* Error state */}
			{generation.status === "error" && (
				<div>
					<p className="text-xs" style={{ color: "var(--color-error)" }}>
						{generation.message}
					</p>
				</div>
			)}
		</div>
	);
}
