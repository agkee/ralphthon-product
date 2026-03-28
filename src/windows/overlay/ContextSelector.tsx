import { useEffect } from "react";

export interface ContextItem {
	id: number;
	number: number;
	title: string;
	summary: string;
}

interface ContextSelectorProps {
	contexts: ContextItem[];
	onSelect: (context: ContextItem) => void;
	onDismiss: () => void;
}

export function ContextSelector({
	contexts,
	onSelect,
	onDismiss,
}: ContextSelectorProps) {
	useEffect(() => {
		function handleKeyDown(e: KeyboardEvent) {
			if (e.key === "Escape") {
				e.preventDefault();
				onDismiss();
				return;
			}

			// Number keys 1-9 for quick selection
			const num = Number.parseInt(e.key, 10);
			if (num >= 1 && num <= 9) {
				const match = contexts.find((c) => c.number === num);
				if (match) {
					e.preventDefault();
					onSelect(match);
				}
			}
		}

		window.addEventListener("keydown", handleKeyDown);
		return () => window.removeEventListener("keydown", handleKeyDown);
	}, [contexts, onSelect, onDismiss]);

	if (contexts.length === 0) {
		return (
			<div className="py-4 px-1 text-center">
				<p
					className="text-sm font-medium"
					style={{ color: "var(--color-text-secondary)" }}
				>
					No contexts yet
				</p>
				<p
					className="text-xs mt-1"
					style={{ color: "var(--color-text-secondary)", opacity: 0.7 }}
				>
					Create one in Context Studio
				</p>
			</div>
		);
	}

	return (
		<div className="flex flex-col gap-0.5">
			{contexts.map((ctx) => (
				<button
					key={ctx.id}
					type="button"
					onClick={() => onSelect(ctx)}
					className="flex items-start gap-3 px-3 py-2.5 rounded-lg text-left transition-colors hover:bg-black/5 dark:hover:bg-white/10 cursor-default"
				>
					<span
						className="text-sm font-semibold tabular-nums shrink-0 mt-px"
						style={{ color: "var(--color-text-secondary)" }}
					>
						*{ctx.number}
					</span>
					<div className="flex flex-col min-w-0">
						<span
							className="text-sm font-medium truncate"
							style={{ color: "var(--color-text)" }}
						>
							{ctx.title}
						</span>
						{ctx.summary && (
							<span
								className="text-xs truncate mt-0.5"
								style={{ color: "var(--color-text-secondary)" }}
							>
								{ctx.summary}
							</span>
						)}
					</div>
				</button>
			))}
		</div>
	);
}
