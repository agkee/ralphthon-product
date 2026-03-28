import { useEffect, useRef, useState } from "react";

interface SettingsProps {
	onBack: () => void;
}

export function Settings({ onBack }: SettingsProps) {
	const [currentKey, setCurrentKey] = useState<string | null>(null);
	const [loading, setLoading] = useState(true);
	const [newKey, setNewKey] = useState("");
	const [editing, setEditing] = useState(false);
	const [validating, setValidating] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [saved, setSaved] = useState(false);
	const [wordCount, setWordCount] = useState("100");
	const inputRef = useRef<HTMLInputElement>(null);

	useEffect(() => {
		window.asterisk.apiKey.get().then((key) => {
			setCurrentKey(key);
			setLoading(false);
		});
		window.asterisk.settings.get("generation_word_count").then((val) => {
			if (val) setWordCount(val);
		});
	}, []);

	useEffect(() => {
		if (editing) {
			inputRef.current?.focus();
		}
	}, [editing]);

	function obfuscateKey(key: string): string {
		if (key.length <= 8) return "sk-...";
		return `${key.slice(0, 5)}...${key.slice(-4)}`;
	}

	async function handleSave() {
		const trimmed = newKey.trim();
		if (!trimmed) {
			setError("Please enter your API key");
			return;
		}

		setValidating(true);
		setError(null);
		setSaved(false);

		try {
			const result = await window.asterisk.apiKey.validate(trimmed);
			if (result.valid) {
				await window.asterisk.apiKey.set(trimmed);
				setCurrentKey(trimmed);
				setEditing(false);
				setNewKey("");
				setSaved(true);
				setTimeout(() => setSaved(false), 2000);
			} else {
				setError(result.error ?? "Invalid API key");
			}
		} catch {
			setError("Could not validate key. Check your connection.");
		} finally {
			setValidating(false);
		}
	}

	return (
		<div
			className="flex flex-col"
			style={{ background: "var(--color-bg)", minHeight: "100dvh" }}
		>
			{/* Header */}
			<div
				className="flex items-center gap-3"
				style={{
					paddingLeft: 80,
					paddingTop: 40,
					paddingRight: 24,
					paddingBottom: 16,
				}}
			>
				<button
					type="button"
					onClick={onBack}
					className="p-1 rounded-lg transition-colors"
					style={{ color: "var(--color-text-secondary)" }}
					aria-label="Back"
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
						<path d="M11.25 13.5L6.75 9l4.5-4.5" />
					</svg>
				</button>
				<h1
					className="text-lg font-semibold tracking-tight"
					style={{ color: "var(--color-text)" }}
				>
					Settings
				</h1>
			</div>

			{/* Content */}
			<div className="flex-1 overflow-y-auto px-6">
				<div className="max-w-md" style={{ marginLeft: 56 }}>
					{/* API Key Section */}
					<section>
						<h2
							className="text-sm font-medium"
							style={{ color: "var(--color-text)" }}
						>
							OpenAI API Key
						</h2>
						<p
							className="mt-1 text-xs leading-relaxed"
							style={{ color: "var(--color-text-secondary)" }}
						>
							Your key is stored securely in macOS Keychain.
						</p>

						{loading ? null : !editing ? (
							<div className="mt-4 flex items-center gap-3">
								<span
									className="text-sm font-mono"
									style={{ color: "var(--color-text)" }}
								>
									{currentKey ? obfuscateKey(currentKey) : "No key set"}
								</span>
								<button
									type="button"
									onClick={() => {
										setEditing(true);
										setError(null);
										setSaved(false);
									}}
									className="text-xs font-medium px-3 py-1 rounded-lg transition-colors"
									style={{
										background: "var(--color-bg-secondary)",
										color: "var(--color-text)",
										border: "1px solid var(--color-border)",
									}}
								>
									{currentKey ? "Update" : "Add key"}
								</button>
								{saved && (
									<span
										className="text-xs"
										style={{ color: "var(--color-text-secondary)" }}
									>
										Saved
									</span>
								)}
							</div>
						) : (
							<div className="mt-4">
								<input
									ref={inputRef}
									type="password"
									value={newKey}
									onChange={(e) => setNewKey(e.target.value)}
									onKeyDown={(e) => {
										if (e.key === "Enter" && !validating) handleSave();
										if (e.key === "Escape") {
											setEditing(false);
											setNewKey("");
											setError(null);
										}
									}}
									placeholder="sk-..."
									className="w-full px-3 py-2 text-sm rounded-lg border outline-none transition-colors"
									style={{
										background: "var(--color-bg)",
										borderColor: error
											? "var(--color-error)"
											: "var(--color-border)",
										color: "var(--color-text)",
									}}
								/>

								{error && (
									<p className="mt-2 text-xs" style={{ color: "var(--color-error)" }}>
										{error}
									</p>
								)}

								<div className="mt-3 flex items-center gap-2">
									<button
										type="button"
										onClick={handleSave}
										disabled={validating}
										className="px-4 py-1.5 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
										style={{
											background: "var(--color-accent)",
											color: "var(--color-bg)",
										}}
									>
										{validating ? "Validating..." : "Save"}
									</button>
									<button
										type="button"
										onClick={() => {
											setEditing(false);
											setNewKey("");
											setError(null);
										}}
										className="px-4 py-1.5 text-sm font-medium rounded-lg transition-colors"
										style={{
											color: "var(--color-text-secondary)",
										}}
									>
										Cancel
									</button>
								</div>
							</div>
						)}
					</section>

						{/* Word Count Section */}
						<section className="mt-10">
							<h2
								className="text-sm font-medium"
								style={{ color: "var(--color-text)" }}
							>
								Generation Word Count
							</h2>
							<p
								className="mt-1 text-xs leading-relaxed"
								style={{ color: "var(--color-text-secondary)" }}
							>
								Guide how long generated text should be. This is a soft target, not a hard limit.
							</p>
							<div className="mt-4 flex items-center gap-4">
								<input
									type="range"
									min="25"
									max="500"
									step="25"
									value={wordCount}
									onChange={(e) => {
										setWordCount(e.target.value);
										window.asterisk.settings.set(
											"generation_word_count",
											e.target.value,
										);
									}}
									className="flex-1 accent-[var(--color-accent)]"
								/>
								<span
									className="text-sm font-mono tabular-nums"
									style={{
										color: "var(--color-text)",
										minWidth: 64,
										textAlign: "right",
									}}
								>
									~{wordCount} words
								</span>
							</div>
						</section>
				</div>
			</div>
		</div>
	);
}
