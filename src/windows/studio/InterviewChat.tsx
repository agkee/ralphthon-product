import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

export interface InterviewMessage {
	role: "user" | "assistant";
	content: string;
	stepIndex: number;
}

interface InterviewChatProps {
	contextId: number;
	onComplete: () => void;
}

const OPENING_QUESTION = "What are you working on?";
const EXAMPLE_CHIPS = [
	"How I talk about my startup",
	"My travel writing voice",
	"A project I'm leading",
	"My professional tone",
];
const MAX_FOLLOW_UPS = 5;

const spring = { type: "spring" as const, stiffness: 100, damping: 20 };

export function InterviewChat({ contextId, onComplete }: InterviewChatProps) {
	const [messages, setMessages] = useState<InterviewMessage[]>([]);
	const [input, setInput] = useState("");
	const [loading, setLoading] = useState(false);
	const [stepIndex, setStepIndex] = useState(0);
	const inputRef = useRef<HTMLTextAreaElement>(null);
	const scrollRef = useRef<HTMLDivElement>(null);

	function scrollToBottom() {
		if (scrollRef.current?.scrollTo) {
			scrollRef.current.scrollTo({
				top: scrollRef.current.scrollHeight,
				behavior: "smooth",
			});
		}
	}

	// Load existing messages on mount (for resume support)
	useEffect(() => {
		window.asterisk.interview
			.getMessages(contextId)
			.then((msgs: InterviewMessage[]) => {
				if (msgs.length > 0) {
					setMessages(msgs);
					const lastMsg = msgs[msgs.length - 1];
					setStepIndex(lastMsg.stepIndex + (lastMsg.role === "user" ? 0 : 1));
				}
			});
	}, [contextId]);

	async function handleSubmit() {
		const text = input.trim();
		if (!text || loading) return;

		const userMsg: InterviewMessage = {
			role: "user",
			content: text,
			stepIndex,
		};
		setMessages((prev) => [...prev, userMsg]);
		setInput("");
		setLoading(true);
		requestAnimationFrame(scrollToBottom);

		try {
			await window.asterisk.interview.addMessage(contextId, userMsg);

			// Count user messages to check if interview is complete
			const userMessageCount =
				messages.filter((m) => m.role === "user").length + 1;

			if (userMessageCount > MAX_FOLLOW_UPS) {
				// 6th user answer (opening + 5 follow-ups) → synthesis
				onComplete();
				return;
			}

			// Get next AI question
			const aiResponse =
				await window.asterisk.interview.getNextQuestion(contextId);
			const aiMsg: InterviewMessage = {
				role: "assistant",
				content: aiResponse,
				stepIndex: stepIndex + 1,
			};
			setMessages((prev) => [...prev, aiMsg]);
			setStepIndex(stepIndex + 2);
			await window.asterisk.interview.addMessage(contextId, aiMsg);
			requestAnimationFrame(scrollToBottom);
		} catch {
			// On error, remove the optimistic user message
			setMessages((prev) => prev.slice(0, -1));
			setInput(text);
		} finally {
			setLoading(false);
			inputRef.current?.focus();
		}
	}

	function handleChipClick(chip: string) {
		setInput(chip);
		inputRef.current?.focus();
	}

	function handleKeyDown(e: React.KeyboardEvent) {
		if (e.key === "Enter" && !e.shiftKey) {
			e.preventDefault();
			handleSubmit();
		}
	}

	const showOpening = messages.length === 0;
	const userAnswerCount = messages.filter((m) => m.role === "user").length;
	const progress = Math.min(userAnswerCount / (MAX_FOLLOW_UPS + 1), 1);

	return (
		<div
			className="flex flex-col"
			style={{
				background: "var(--color-bg)",
				minHeight: "100dvh",
			}}
		>
			{/* Progress — thin, quiet line */}
			<div
				className="fixed top-0 left-0 right-0 z-10"
				style={{ height: 2, background: "var(--color-border)" }}
			>
				<motion.div
					className="h-full"
					style={{ background: "var(--color-text)" }}
					initial={{ width: "0%" }}
					animate={{ width: `${progress * 100}%` }}
					transition={{ ...spring, stiffness: 60 }}
				/>
			</div>

			{/* Scrollable message area */}
			<div
				ref={scrollRef}
				className="flex-1 overflow-y-auto"
				style={{ paddingBottom: 160 }}
			>
				<div className="max-w-xl mx-auto px-6 pt-16">
					{/* Opening state — centered, prominent */}
					<AnimatePresence mode="wait">
						{showOpening && (
							<motion.div
								key="opening"
								initial={{ opacity: 0, y: 20 }}
								animate={{ opacity: 1, y: 0 }}
								exit={{ opacity: 0, y: -10 }}
								transition={spring}
								className="pt-24 pb-8"
							>
								<p
									className="text-xs font-medium tracking-wide uppercase mb-6"
									style={{ color: "var(--color-text-secondary)" }}
								>
									New context
								</p>
								<h1
									className="text-3xl font-semibold tracking-tight leading-tight"
									style={{ color: "var(--color-text)" }}
								>
									{OPENING_QUESTION}
								</h1>
								<div className="flex flex-wrap gap-2 mt-8">
									{EXAMPLE_CHIPS.map((chip) => (
										<button
											key={chip}
											type="button"
											onClick={() => handleChipClick(chip)}
											className="px-3 py-1.5 text-xs rounded-lg transition-all"
											style={{
												background: "var(--color-bg-secondary)",
												color: "var(--color-text-secondary)",
												border: "1px solid var(--color-border)",
											}}
										>
											{chip}
										</button>
									))}
								</div>
							</motion.div>
						)}
					</AnimatePresence>

					{/* Conversation thread */}
					{messages.length > 0 && (
						<div className="space-y-10 pt-12">
							{/* Show opening question as first in thread */}
							<motion.div
								initial={{ opacity: 0 }}
								animate={{ opacity: 1 }}
								transition={{ duration: 0.3 }}
							>
								<p
									className="text-xs font-medium tracking-wide uppercase mb-3"
									style={{ color: "var(--color-text-secondary)" }}
								>
									New context
								</p>
								<p
									className="text-lg font-medium leading-relaxed"
									style={{ color: "var(--color-text)" }}
								>
									{OPENING_QUESTION}
								</p>
							</motion.div>

							{messages.map((msg, i) => (
								<motion.div
									key={`${msg.role}-${msg.stepIndex}`}
									initial={{ opacity: 0, y: 12 }}
									animate={{ opacity: 1, y: 0 }}
									transition={{
										...spring,
										delay: i === messages.length - 1 ? 0.1 : 0,
									}}
								>
									{msg.role === "user" ? (
										<p
											className="text-base leading-relaxed"
											style={{
												color: "var(--color-text)",
												opacity: 0.7,
											}}
										>
											{msg.content}
										</p>
									) : (
										<p
											className="text-lg font-medium leading-relaxed"
											style={{ color: "var(--color-text)" }}
										>
											{msg.content}
										</p>
									)}
								</motion.div>
							))}

							{/* Typing indicator */}
							<AnimatePresence>
								{loading && (
									<motion.div
										initial={{ opacity: 0 }}
										animate={{ opacity: 1 }}
										exit={{ opacity: 0 }}
										transition={{ duration: 0.2 }}
										className="flex gap-1.5 py-2"
										data-testid="typing-indicator"
									>
										{[0, 1, 2].map((dot) => (
											<motion.span
												key={dot}
												className="block w-1.5 h-1.5 rounded-full"
												style={{ background: "var(--color-text-secondary)" }}
												animate={{ opacity: [0.3, 1, 0.3] }}
												transition={{
													duration: 1.2,
													repeat: Number.POSITIVE_INFINITY,
													delay: dot * 0.2,
												}}
											/>
										))}
									</motion.div>
								)}
							</AnimatePresence>
						</div>
					)}
				</div>
			</div>

			{/* Input area — pinned to bottom */}
			<div
				className="fixed bottom-0 left-0 right-0"
				style={{
					background:
						"linear-gradient(to top, var(--color-bg) 60%, transparent)",
					paddingTop: 32,
				}}
			>
				<div className="max-w-xl mx-auto px-6 pb-8">
					<div
						className="relative rounded-xl transition-colors"
						style={{
							background: "var(--color-bg-secondary)",
							border: "1px solid var(--color-border)",
						}}
					>
						<textarea
							ref={inputRef}
							value={input}
							onChange={(e) => setInput(e.target.value)}
							onKeyDown={handleKeyDown}
							disabled={loading}
							placeholder={
								showOpening
									? "Describe what you're working on..."
									: "Continue..."
							}
							rows={1}
							className="w-full px-4 py-3 text-sm bg-transparent outline-none resize-none disabled:opacity-40"
							style={{
								color: "var(--color-text)",
								minHeight: 44,
								maxHeight: 120,
							}}
						/>
						<div className="flex items-center justify-end px-3 pb-2">
							<button
								type="button"
								onClick={handleSubmit}
								disabled={loading || !input.trim()}
								className="p-1.5 rounded-lg transition-opacity disabled:opacity-20"
								style={{ color: "var(--color-text)" }}
								aria-label="Send"
							>
								<svg
									width="16"
									height="16"
									viewBox="0 0 16 16"
									fill="none"
									role="img"
									aria-label="Send"
								>
									<path
										d="M8 13V3M8 3L3.5 7.5M8 3L12.5 7.5"
										stroke="currentColor"
										strokeWidth="1.5"
										strokeLinecap="round"
										strokeLinejoin="round"
									/>
								</svg>
							</button>
						</div>
					</div>
					<p
						className="text-center text-xs mt-3"
						style={{ color: "var(--color-text-secondary)", opacity: 0.5 }}
					>
						{userAnswerCount} of {MAX_FOLLOW_UPS + 1}
					</p>
				</div>
			</div>
		</div>
	);
}
