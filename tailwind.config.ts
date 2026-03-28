import type { Config } from "tailwindcss";

const config: Config = {
	content: ["./index.html", "./src/**/*.{ts,tsx}"],
	theme: {
		extend: {
			fontFamily: {
				sans: ["var(--font-sans)"],
				mono: ["var(--font-mono)"],
			},
			colors: {
				bg: {
					DEFAULT: "var(--color-bg)",
					secondary: "var(--color-bg-secondary)",
				},
				surface: {
					DEFAULT: "var(--color-surface)",
					hover: "var(--color-surface-hover)",
				},
				text: {
					DEFAULT: "var(--color-text)",
					secondary: "var(--color-text-secondary)",
				},
				border: "var(--color-border)",
				accent: {
					DEFAULT: "var(--color-accent)",
					hover: "var(--color-accent-hover)",
				},
				error: "var(--color-error)",
				success: "var(--color-success)",
			},
			borderRadius: {
				sm: "var(--radius-sm)",
				md: "var(--radius-md)",
				lg: "var(--radius-lg)",
				xl: "var(--radius-xl)",
			},
			boxShadow: {
				sm: "var(--shadow-sm)",
				md: "var(--shadow-md)",
				lg: "var(--shadow-lg)",
				overlay: "var(--shadow-overlay)",
			},
			transitionTimingFunction: {
				out: "var(--ease-out)",
			},
			transitionDuration: {
				fast: "var(--duration-fast)",
				normal: "var(--duration-normal)",
			},
		},
	},
	plugins: [],
};

export default config;
