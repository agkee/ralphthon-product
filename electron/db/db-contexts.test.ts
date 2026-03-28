// @vitest-environment node
import Database from "better-sqlite3";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
	createContext,
	deleteContext,
	getAllContexts,
	getContextById,
	updateContext,
} from "./contexts";
import { runMigrations } from "./schema";

describe("context CRUD", () => {
	let db: Database.Database;

	beforeEach(() => {
		db = new Database(":memory:");
		db.pragma("journal_mode = WAL");
		db.pragma("foreign_keys = ON");
		runMigrations(db);
	});

	afterEach(() => {
		db.close();
	});

	it("creates a context with auto-assigned number", () => {
		const ctx = createContext(db, {
			title: "Founder - AI Infra",
			summary: "Writes about AI infrastructure",
			full_context_block: "Full context here",
		});

		expect(ctx.id).toBe(1);
		expect(ctx.number).toBe(1);
		expect(ctx.title).toBe("Founder - AI Infra");
		expect(ctx.status).toBe("interviewing");
	});

	it("assigns sequential numbers", () => {
		createContext(db, { title: "A", summary: "s", full_context_block: "c" });
		const second = createContext(db, {
			title: "B",
			summary: "s",
			full_context_block: "c",
		});
		expect(second.number).toBe(2);
	});

	it("gets context by id", () => {
		const created = createContext(db, {
			title: "Test",
			summary: "s",
			full_context_block: "c",
		});
		const fetched = getContextById(db, created.id);
		expect(fetched).toBeDefined();
		expect(fetched?.title).toBe("Test");
	});

	it("returns undefined for non-existent id", () => {
		expect(getContextById(db, 999)).toBeUndefined();
	});

	it("gets all contexts ordered by number", () => {
		createContext(db, { title: "A", summary: "s", full_context_block: "c" });
		createContext(db, { title: "B", summary: "s", full_context_block: "c" });
		createContext(db, { title: "C", summary: "s", full_context_block: "c" });

		const all = getAllContexts(db);
		expect(all).toHaveLength(3);
		expect(all[0].number).toBe(1);
		expect(all[2].number).toBe(3);
	});

	it("updates context fields", () => {
		const ctx = createContext(db, {
			title: "Old",
			summary: "s",
			full_context_block: "c",
		});
		const updated = updateContext(db, ctx.id, {
			title: "New",
			status: "complete",
		});
		expect(updated?.title).toBe("New");
		expect(updated?.status).toBe("complete");
	});

	it("status transitions: interviewing → synthesizing → complete", () => {
		const ctx = createContext(db, {
			title: "T",
			summary: "s",
			full_context_block: "c",
		});
		expect(ctx.status).toBe("interviewing");

		const synth = updateContext(db, ctx.id, { status: "synthesizing" });
		expect(synth?.status).toBe("synthesizing");

		const complete = updateContext(db, ctx.id, { status: "complete" });
		expect(complete?.status).toBe("complete");
	});

	it("deletes a context", () => {
		const ctx = createContext(db, {
			title: "T",
			summary: "s",
			full_context_block: "c",
		});
		expect(deleteContext(db, ctx.id)).toBe(true);
		expect(getContextById(db, ctx.id)).toBeUndefined();
	});

	it("returns false when deleting non-existent context", () => {
		expect(deleteContext(db, 999)).toBe(false);
	});
});
