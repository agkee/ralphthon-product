import { useEffect, useState } from "react";

export interface ContextSummary {
	id: number;
	number: number;
	title: string;
	summary: string;
	status: "interviewing" | "synthesizing" | "complete";
}

interface ContextListProps {
	onNewContext?: () => void;
	onOpenSettings?: () => void;
	onSelectContext?: (id: number) => void;
}

export function ContextList({ onNewContext, onOpenSettings, onSelectContext }: ContextListProps) {
	const [contexts, setContexts] = useState<ContextSummary[]>([]);
	const [loading, setLoading] = useState(true);

	useEffect(() => {
		window.asterisk.contexts
			.getAll()
			.then((data) => {
				setContexts(data);
			})
			.finally(() => setLoading(false));
	}, []);

	return (
		<div
			className="flex flex-col"
			style={{ background: "var(--color-bg)", minHeight: "100dvh" }}
		>
			{/* Header — positioned to avoid traffic light buttons */}
			<div
				className="flex items-center justify-between"
				style={{
					paddingLeft: 80,
					paddingTop: 40,
					paddingRight: 24,
					paddingBottom: 16,
				}}
			>
				<h1
					className="text-lg font-semibold tracking-tight"
					style={{ color: "var(--color-text)" }}
				>
					Asterisk*
				</h1>
				<div className="flex items-center gap-2">
					<button
						type="button"
						onClick={onOpenSettings}
						className="p-1.5 rounded-lg transition-colors"
						style={{ color: "var(--color-text-secondary)" }}
						aria-label="Settings"
					>
						<svg
							width="18"
							height="18"
							viewBox="0 0 18 18"
							fill="none"
							stroke="currentColor"
							strokeWidth="1.5"
							strokeLinecap="round"
							strokeLinejoin="round"
						>
							<path d="M9 11.25a2.25 2.25 0 1 0 0-4.5 2.25 2.25 0 0 0 0 4.5Z" />
							<path d="M14.55 11.25a1.2 1.2 0 0 0 .24 1.32l.04.04a1.46 1.46 0 1 1-2.06 2.06l-.04-.04a1.2 1.2 0 0 0-1.32-.24 1.2 1.2 0 0 0-.73 1.1v.11a1.46 1.46 0 0 1-2.91 0v-.06a1.2 1.2 0 0 0-.79-1.1 1.2 1.2 0 0 0-1.32.24l-.04.04a1.46 1.46 0 1 1-2.06-2.06l.04-.04a1.2 1.2 0 0 0 .24-1.32 1.2 1.2 0 0 0-1.1-.73h-.11a1.46 1.46 0 0 1 0-2.91h.06a1.2 1.2 0 0 0 1.1-.79 1.2 1.2 0 0 0-.24-1.32l-.04-.04a1.46 1.46 0 1 1 2.06-2.06l.04.04a1.2 1.2 0 0 0 1.32.24h.06a1.2 1.2 0 0 0 .73-1.1v-.11a1.46 1.46 0 0 1 2.91 0v.06a1.2 1.2 0 0 0 .73 1.1 1.2 1.2 0 0 0 1.32-.24l.04-.04a1.46 1.46 0 1 1 2.06 2.06l-.04.04a1.2 1.2 0 0 0-.24 1.32v.06a1.2 1.2 0 0 0 1.1.73h.11a1.46 1.46 0 0 1 0 2.91h-.06a1.2 1.2 0 0 0-1.1.73Z" />
						</svg>
					</button>
					<button
						type="button"
						onClick={onNewContext}
						className="px-4 py-1.5 text-sm font-medium rounded-lg transition-colors"
						style={{
							background: "var(--color-accent)",
							color: "var(--color-bg)",
						}}
					>
						New *
					</button>
				</div>
			</div>

			{/* Context list */}
			<div className="flex-1 overflow-y-auto px-6">
				{loading ? null : contexts.length === 0 ? (
					<EmptyState />
				) : (
					<ul className="space-y-2">
						{contexts.map((ctx) => (
							<ContextRow
								key={ctx.id}
								context={ctx}
								onClick={() => onSelectContext?.(ctx.id)}
								onDelete={async () => {
									await window.asterisk.contexts.delete(ctx.id);
									setContexts((prev) => prev.filter((c) => c.id !== ctx.id));
								}}
							/>
						))}
					</ul>
				)}
			</div>
		</div>
	);
}

function EmptyState() {
	return (
		<div className="flex flex-col items-center justify-center h-full -mt-10">
			<span
				className="text-5xl font-light"
				style={{ color: "var(--color-text-secondary)" }}
			>
				*
			</span>
			<p
				className="mt-4 text-sm"
				style={{ color: "var(--color-text-secondary)" }}
			>
				No contexts yet
			</p>
			<p
				className="mt-1 text-xs"
				style={{ color: "var(--color-text-secondary)" }}
			>
				Create your first * to get started
			</p>
		</div>
	);
}

function ContextRow({ context, onClick, onDelete }: { context: ContextSummary; onClick?: () => void; onDelete?: () => void }) {
	return (
		<li
			className="flex items-start gap-3 p-3 rounded-xl cursor-pointer transition-colors group"
			style={{ background: "var(--color-bg-secondary)" }}
			onClick={onClick}
			onKeyDown={(e) => e.key === "Enter" && onClick?.()}
		>
			<span
				className="text-sm font-semibold tabular-nums mt-0.5"
				style={{ color: "var(--color-text-secondary)", minWidth: 24 }}
			>
				*{context.number}
			</span>
			<div className="flex-1 min-w-0">
				<p
					className="text-sm font-medium truncate"
					style={{ color: "var(--color-text)" }}
				>
					{context.title}
				</p>
				<p
					className="text-xs mt-0.5 truncate"
					style={{ color: "var(--color-text-secondary)" }}
				>
					{context.summary}
				</p>
			</div>
			{context.status !== "complete" && (
				<span
					className="text-xs px-2 py-0.5 rounded-full"
					style={{
						background: "var(--color-border)",
						color: "var(--color-text-secondary)",
					}}
				>
					{context.status}
				</span>
			)}
			<button
				type="button"
				className="opacity-0 group-hover:opacity-100 transition-opacity p-1 rounded-md"
				style={{ color: "var(--color-text-secondary)" }}
				aria-label="Delete context"
				onClick={(e) => {
					e.stopPropagation();
					onDelete?.();
				}}
			>
				<svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
					<line x1="3" y1="3" x2="11" y2="11" />
					<line x1="11" y1="3" x2="3" y2="11" />
				</svg>
			</button>
		</li>
	);
}
