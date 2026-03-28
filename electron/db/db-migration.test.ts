// @vitest-environment node
import Database from "better-sqlite3";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runMigrations } from "./schema";

describe("runMigrations", () => {
	let db: Database.Database;

	beforeEach(() => {
		db = new Database(":memory:");
		db.pragma("journal_mode = WAL");
		db.pragma("foreign_keys = ON");
	});

	afterEach(() => {
		db.close();
	});

	it("creates all three tables", () => {
		runMigrations(db);

		const tables = db
			.prepare(
				"SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name",
			)
			.all() as { name: string }[];

		const names = tables.map((t) => t.name);
		expect(names).toContain("contexts");
		expect(names).toContain("interview_messages");
		expect(names).toContain("settings");
	});

	it("is idempotent — running twice causes no errors", () => {
		runMigrations(db);
		expect(() => runMigrations(db)).not.toThrow();

		const tables = db
			.prepare(
				"SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name",
			)
			.all() as { name: string }[];

		expect(tables).toHaveLength(3);
	});

	it("WAL pragma is accepted without error", () => {
		// In-memory databases report 'memory' instead of 'wal', but the pragma
		// call itself must succeed. File-based databases will return 'wal'.
		const mode = db.pragma("journal_mode") as { journal_mode: string }[];
		expect(["wal", "memory"]).toContain(mode[0].journal_mode);
	});

	it("enables foreign keys", () => {
		runMigrations(db);

		// Insert a context so we can test FK
		db.prepare(
			"INSERT INTO contexts (number, title, summary, full_context_block) VALUES (1, 'test', 'test', 'test')",
		).run();

		// FK should prevent inserting a message with invalid context_id
		expect(() =>
			db
				.prepare(
					"INSERT INTO interview_messages (context_id, role, content, step_index) VALUES (999, 'user', 'hello', 0)",
				)
				.run(),
		).toThrow();
	});
});
