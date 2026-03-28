import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useState } from "react";

interface ContextData {
	id: number;
	number: number;
	title: string;
	how_asterisk_writes_for_you: string | null;
	summary: string;
	full_context_block: string;
	dimensions_json: string | null;
	key_signals_json: string | null;
}

interface ContextPreviewProps {
	contextId: number;
	onSave: () => void;
}

const spring = { type: "spring" as const, stiffness: 60, damping: 22 };

/**
 * Progressive disclosure stages:
 * 0 = loading context
 * 1 = "How Asterisk* writes for you" (the hook)
 * 2 = Context dimensions (evidence)
 * 3 = Full context block (the artifact)
 * 4 = Save CTA revealed
 */
const STAGE_DELAYS = [0, 0, 1800, 3200, 4600];

export function ContextPreview({ contextId, onSave }: ContextPreviewProps) {
	const [context, setContext] = useState<ContextData | null>(null);
	const [stage, setStage] = useState(0);

	useEffect(() => {
		window.asterisk.contexts.getById(contextId).then((ctx) => {
			if (ctx) {
				setContext(ctx);
				setStage(1);
			}
		});
	}, [contextId]);

	// Progressive disclosure timer
	useEffect(() => {
		if (stage < 1 || stage >= 4) return;

		const nextDelay = STAGE_DELAYS[stage + 1] - STAGE_DELAYS[stage];
		const timer = setTimeout(() => setStage((s) => s + 1), nextDelay);
		return () => clearTimeout(timer);
	}, [stage]);

	if (!context) {
		return (
			<div
				className="flex items-center justify-center"
				style={{ background: "var(--color-bg)", minHeight: "100dvh" }}
			/>
		);
	}

	const dimensions = parseDimensionsText(context.dimensions_json);
	const keySignals = parseKeySignalsText(context.key_signals_json);

	return (
		<div
			className="flex flex-col"
			style={{ background: "var(--color-bg)", minHeight: "100dvh" }}
		>
			<div className="flex-1 overflow-y-auto" style={{ paddingBottom: 120 }}>
				<div className="max-w-lg mx-auto px-6 pt-20">
					{/* Section header — context number and title */}
					<AnimatePresence>
						{stage >= 1 && (
							<motion.div
								initial={{ opacity: 0 }}
								animate={{ opacity: 1 }}
								transition={{ duration: 0.6 }}
								className="mb-16"
							>
								<p
									className="text-xs font-medium tracking-wide uppercase mb-1"
									style={{ color: "var(--color-text-secondary)" }}
								>
									*{context.number}
								</p>
								<h1
									className="text-xl font-semibold tracking-tight"
									style={{ color: "var(--color-text)" }}
								>
									{context.title}
								</h1>
							</motion.div>
						)}
					</AnimatePresence>

					{/* Stage 1: How Asterisk* writes for you — the emotional hook */}
					<AnimatePresence>
						{stage >= 1 && context.how_asterisk_writes_for_you && (
							<motion.section
								data-testid="preview-writes-for-you"
								initial={{ opacity: 0, y: 24 }}
								animate={{ opacity: 1, y: 0 }}
								transition={{ ...spring, delay: 0.3 }}
								className="mb-16"
							>
								<p
									className="text-xs font-medium tracking-wide uppercase mb-4"
									style={{ color: "var(--color-text-secondary)" }}
								>
									How Asterisk* writes for you
								</p>
								<p
									className="text-lg leading-relaxed"
									style={{ color: "var(--color-text)" }}
								>
									{renderBold(context.how_asterisk_writes_for_you)}
								</p>
							</motion.section>
						)}
					</AnimatePresence>

					{/* Stage 2: Dimensions — grounded evidence using their own words */}
					<AnimatePresence>
						{stage >= 2 && dimensions && (
							<motion.section
								data-testid="preview-dimensions"
								initial={{ opacity: 0, y: 24 }}
								animate={{ opacity: 1, y: 0 }}
								transition={spring}
								className="mb-16"
							>
								<p
									className="text-xs font-medium tracking-wide uppercase mb-4"
									style={{ color: "var(--color-text-secondary)" }}
								>
									What makes this context yours
								</p>
								<div
									className="space-y-4 text-sm leading-relaxed"
									style={{ color: "var(--color-text)", opacity: 0.85 }}
								>
									{dimensions
										.split("\n\n")
										.filter(Boolean)
										.map((paragraph) => (
											<p key={paragraph.slice(0, 40)}>{renderBold(paragraph.trim())}</p>
										))}
								</div>
							</motion.section>
						)}
					</AnimatePresence>

					{/* Stage 3: Full context block — the portable artifact */}
					<AnimatePresence>
						{stage >= 3 && (
							<motion.section
								data-testid="preview-context-block"
								initial={{ opacity: 0, y: 24 }}
								animate={{ opacity: 1, y: 0 }}
								transition={spring}
								className="mb-16"
							>
								<p
									className="text-xs font-medium tracking-wide uppercase mb-4"
									style={{ color: "var(--color-text-secondary)" }}
								>
									Your context block
								</p>
								<div
									className="rounded-xl p-5 text-sm leading-relaxed"
									style={{
										background: "var(--color-surface)",
										color: "var(--color-text)",
										border: "1px solid var(--color-border)",
										boxShadow: "var(--shadow-md)",
									}}
								>
									{context.full_context_block
										.split("\n\n")
										.filter(Boolean)
										.map((paragraph) => (
											<p
												key={paragraph.slice(0, 40)}
												className="mb-3 last:mb-0"
											>
												{renderBold(paragraph.trim())}
											</p>
										))}
								</div>

								{/* Key signals — compact, beneath the block */}
								{keySignals && (
									<motion.div
										initial={{ opacity: 0 }}
										animate={{ opacity: 1 }}
										transition={{ duration: 0.5, delay: 0.4 }}
										className="mt-6"
									>
										<p
											className="text-xs font-medium tracking-wide uppercase mb-3"
											style={{ color: "var(--color-text-secondary)" }}
										>
											Key signals
										</p>
										<div
											className="text-xs leading-relaxed space-y-1.5"
											style={{ color: "var(--color-text-secondary)" }}
										>
											{keySignals
												.split("\n")
												.filter((l) => l.trim())
												.map((line) => (
													<p key={line.slice(0, 40)}>
														{renderBold(line.trim().replace(/^[-*]\s*/, ""))}
													</p>
												))}
										</div>
									</motion.div>
								)}
							</motion.section>
						)}
					</AnimatePresence>
				</div>
			</div>

			{/* Save CTA — pinned to bottom, appears at stage 4 */}
			<AnimatePresence>
				{stage >= 4 && (
					<motion.div
						data-testid="preview-save-cta"
						initial={{ opacity: 0, y: 20 }}
						animate={{ opacity: 1, y: 0 }}
						transition={spring}
						className="fixed bottom-0 left-0 right-0"
						style={{
							background:
								"linear-gradient(to top, var(--color-bg) 70%, transparent)",
							paddingTop: 40,
						}}
					>
						<div className="max-w-lg mx-auto px-6 pb-10">
							<button
								type="button"
								onClick={onSave}
								className="w-full py-3 text-sm font-medium rounded-xl transition-all active:scale-[0.98]"
								style={{
									background: "var(--color-accent)",
									color: "var(--color-bg)",
									boxShadow: "var(--shadow-md)",
								}}
							>
								Save this *
							</button>
						</div>
					</motion.div>
				)}
			</AnimatePresence>
		</div>
	);
}

/**
 * Render inline markdown bold (**text**) as <strong> elements.
 */
function renderBold(text: string): React.ReactNode[] {
	const parts = text.split(/(\*\*[^*]+\*\*)/g);
	return parts.map((part, i) => {
		const boldMatch = part.match(/^\*\*(.+)\*\*$/);
		if (boldMatch) {
			return <strong key={i}>{boldMatch[1]}</strong>;
		}
		return part;
	});
}

function parseDimensionsText(json: string | null): string | null {
	if (!json) return null;
	try {
		const parsed = JSON.parse(json);
		return parsed.text || null;
	} catch {
		return null;
	}
}

function parseKeySignalsText(json: string | null): string | null {
	if (!json) return null;
	try {
		const parsed = JSON.parse(json);
		return parsed.text || null;
	} catch {
		return null;
	}
}
