// @vitest-environment node
import Database from "better-sqlite3";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
	clearCache,
	getCachedContextById,
	getCachedContexts,
	invalidateCache,
	populateCache,
} from "./context-cache";
import { createContext, updateContext } from "./db/contexts";
import { runMigrations } from "./db/schema";

describe("context-cache", () => {
	let db: Database.Database;

	beforeEach(() => {
		db = new Database(":memory:");
		db.pragma("journal_mode = WAL");
		db.pragma("foreign_keys = ON");
		runMigrations(db);
		clearCache();
	});

	afterEach(() => {
		db.close();
	});

	it("returns null before population", () => {
		expect(getCachedContexts()).toBeNull();
	});

	it("populates cache from database", () => {
		createContext(db, {
			title: "A",
			summary: "s",
			full_context_block: "c",
		});
		createContext(db, {
			title: "B",
			summary: "s",
			full_context_block: "c",
		});

		populateCache(db);

		const cached = getCachedContexts();
		expect(cached).toHaveLength(2);
		expect(cached![0].title).toBe("A");
		expect(cached![1].title).toBe("B");
	});

	it("getCachedContextById finds cached context", () => {
		const ctx = createContext(db, {
			title: "Test",
			summary: "s",
			full_context_block: "c",
		});
		populateCache(db);

		const found = getCachedContextById(ctx.id);
		expect(found).toBeDefined();
		expect(found!.title).toBe("Test");
	});

	it("getCachedContextById returns undefined for missing id", () => {
		populateCache(db);
		expect(getCachedContextById(999)).toBeUndefined();
	});

	it("getCachedContextById returns undefined when cache not populated", () => {
		expect(getCachedContextById(1)).toBeUndefined();
	});

	it("invalidateCache refreshes from database", () => {
		createContext(db, {
			title: "Original",
			summary: "s",
			full_context_block: "c",
		});
		populateCache(db);
		expect(getCachedContexts()).toHaveLength(1);

		// Add another context directly to DB
		createContext(db, {
			title: "New",
			summary: "s",
			full_context_block: "c",
		});

		// Cache is stale
		expect(getCachedContexts()).toHaveLength(1);

		// After invalidation, cache is fresh
		invalidateCache(db);
		expect(getCachedContexts()).toHaveLength(2);
	});

	it("invalidateCache reflects updates", () => {
		const ctx = createContext(db, {
			title: "Before",
			summary: "s",
			full_context_block: "c",
		});
		populateCache(db);
		expect(getCachedContextById(ctx.id)!.title).toBe("Before");

		updateContext(db, ctx.id, { title: "After" });
		invalidateCache(db);
		expect(getCachedContextById(ctx.id)!.title).toBe("After");
	});

	it("clearCache resets to null", () => {
		createContext(db, {
			title: "A",
			summary: "s",
			full_context_block: "c",
		});
		populateCache(db);
		expect(getCachedContexts()).toHaveLength(1);

		clearCache();
		expect(getCachedContexts()).toBeNull();
	});

	it("populates with empty database", () => {
		populateCache(db);
		expect(getCachedContexts()).toEqual([]);
	});
});
