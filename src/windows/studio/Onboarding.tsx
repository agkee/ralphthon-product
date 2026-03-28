import { useEffect, useRef, useState } from "react";

type Step = "welcome" | "api-key" | "accessibility" | "done";

interface OnboardingProps {
	onComplete: () => void;
}

export function Onboarding({ onComplete }: OnboardingProps) {
	const [step, setStep] = useState<Step>("welcome");
	const [apiKey, setApiKey] = useState("");
	const [validating, setValidating] = useState(false);
	const [error, setError] = useState<string | null>(null);
	const [accessibilityGranted, setAccessibilityGranted] = useState(false);

	async function handleApiKeySubmit() {
		if (!apiKey.trim()) {
			setError("Please enter your API key");
			return;
		}

		setValidating(true);
		setError(null);

		try {
			const result = await window.asterisk.apiKey.validate(apiKey.trim());
			if (result.valid) {
				await window.asterisk.apiKey.set(apiKey.trim());
				setStep("accessibility");
			} else {
				setError(result.error ?? "Invalid API key");
			}
		} catch {
			setError("Could not validate key. Check your connection.");
		} finally {
			setValidating(false);
		}
	}

	async function handleAccessibilityCheck() {
		const granted = await window.asterisk.accessibility.request();
		setAccessibilityGranted(granted);
	}

	async function handleFinish() {
		await window.asterisk.onboarding.complete();
		onComplete();
	}

	return (
		<div
			className="flex flex-col items-center justify-center"
			style={{ background: "var(--color-bg)", minHeight: "100dvh" }}
		>
			<div className="w-full max-w-md px-8">
				{step === "welcome" && (
					<WelcomeStep onNext={() => setStep("api-key")} />
				)}
				{step === "api-key" && (
					<ApiKeyStep
						apiKey={apiKey}
						onChange={setApiKey}
						onSubmit={handleApiKeySubmit}
						validating={validating}
						error={error}
					/>
				)}
				{step === "accessibility" && (
					<AccessibilityStep
						granted={accessibilityGranted}
						onCheck={handleAccessibilityCheck}
						onNext={handleFinish}
					/>
				)}
			</div>

			{/* Step indicator */}
			<div className="flex gap-2 mt-12">
				{(["welcome", "api-key", "accessibility"] as const).map((s) => (
					<div
						key={s}
						className="w-1.5 h-1.5 rounded-full transition-colors"
						style={{
							background:
								s === step ? "var(--color-text)" : "var(--color-border)",
						}}
					/>
				))}
			</div>
		</div>
	);
}

function WelcomeStep({ onNext }: { onNext: () => void }) {
	return (
		<div className="text-center">
			<span
				className="text-6xl font-light block"
				style={{ color: "var(--color-text)" }}
			>
				*
			</span>
			<h1
				className="text-2xl font-semibold tracking-tight mt-6"
				style={{ color: "var(--color-text)" }}
			>
				Welcome to Asterisk
			</h1>
			<p
				className="mt-3 text-sm leading-relaxed"
				style={{ color: "var(--color-text-secondary)" }}
			>
				Your personal writing context, available anywhere you type. Build rich
				contexts through guided conversations, then invoke them with a keyboard
				shortcut to generate text that sounds like you.
			</p>
			<button
				type="button"
				onClick={onNext}
				className="mt-8 px-6 py-2.5 text-sm font-medium rounded-lg transition-colors"
				style={{
					background: "var(--color-accent)",
					color: "var(--color-bg)",
				}}
			>
				Get started
			</button>
		</div>
	);
}

function ApiKeyStep({
	apiKey,
	onChange,
	onSubmit,
	validating,
	error,
}: {
	apiKey: string;
	onChange: (v: string) => void;
	onSubmit: () => void;
	validating: boolean;
	error: string | null;
}) {
	const inputRef = useRef<HTMLInputElement>(null);
	useEffect(() => {
		inputRef.current?.focus();
	}, []);

	return (
		<div>
			<h2
				className="text-xl font-semibold tracking-tight"
				style={{ color: "var(--color-text)" }}
			>
				Connect to OpenAI
			</h2>
			<p
				className="mt-2 text-sm leading-relaxed"
				style={{ color: "var(--color-text-secondary)" }}
			>
				Asterisk uses OpenAI to power interviews and text generation. Your key
				is stored securely in macOS Keychain.
			</p>

			<label
				className="block mt-6 text-xs font-medium"
				style={{ color: "var(--color-text-secondary)" }}
				htmlFor="api-key-input"
			>
				API Key
			</label>
			<input
				ref={inputRef}
				id="api-key-input"
				type="password"
				value={apiKey}
				onChange={(e) => onChange(e.target.value)}
				onKeyDown={(e) => {
					if (e.key === "Enter" && !validating) onSubmit();
				}}
				placeholder="sk-..."
				className="mt-1.5 w-full px-3 py-2 text-sm rounded-lg border outline-none transition-colors"
				style={{
					background: "var(--color-bg)",
					borderColor: error ? "var(--color-error)" : "var(--color-border)",
					color: "var(--color-text)",
				}}
			/>

			{error && (
				<p className="mt-2 text-xs" style={{ color: "var(--color-error)" }}>
					{error}
				</p>
			)}

			<button
				type="button"
				onClick={onSubmit}
				disabled={validating}
				className="mt-4 w-full px-6 py-2.5 text-sm font-medium rounded-lg transition-colors disabled:opacity-50"
				style={{
					background: "var(--color-accent)",
					color: "var(--color-bg)",
				}}
			>
				{validating ? "Validating..." : "Continue"}
			</button>
		</div>
	);
}

function AccessibilityStep({
	granted,
	onCheck,
	onNext,
}: {
	granted: boolean;
	onCheck: () => void;
	onNext: () => void;
}) {
	return (
		<div>
			<h2
				className="text-xl font-semibold tracking-tight"
				style={{ color: "var(--color-text)" }}
			>
				Accessibility Permission
			</h2>
			<p
				className="mt-2 text-sm leading-relaxed"
				style={{ color: "var(--color-text-secondary)" }}
			>
				Asterisk needs Accessibility access to insert generated text directly at
				your cursor. Without it, text will be copied to your clipboard instead.
			</p>

			{!granted ? (
				<button
					type="button"
					onClick={onCheck}
					className="mt-6 w-full px-6 py-2.5 text-sm font-medium rounded-lg transition-colors"
					style={{
						background: "var(--color-bg-secondary)",
						color: "var(--color-text)",
						border: "1px solid var(--color-border)",
					}}
				>
					Open Accessibility Settings
				</button>
			) : (
				<div
					className="mt-6 flex items-center gap-2 text-sm"
					style={{ color: "var(--color-text)" }}
				>
					<svg
						width="16"
						height="16"
						viewBox="0 0 16 16"
						fill="none"
						className="shrink-0"
						role="img"
						aria-label="Check"
					>
						<path
							d="M3 8.5L6.5 12L13 4"
							stroke="currentColor"
							strokeWidth="1.5"
							strokeLinecap="round"
							strokeLinejoin="round"
						/>
					</svg>
					Permission granted
				</div>
			)}

			<button
				type="button"
				onClick={onNext}
				className="mt-6 w-full px-6 py-2.5 text-sm font-medium rounded-lg transition-colors"
				style={{
					background: "var(--color-accent)",
					color: "var(--color-bg)",
				}}
			>
				{granted ? "Create your first *" : "Skip for now"}
			</button>
		</div>
	);
}
