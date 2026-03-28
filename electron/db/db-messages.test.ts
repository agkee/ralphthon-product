// @vitest-environment node
import Database from "better-sqlite3";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { createContext } from "./contexts";
import {
	addMessage,
	deleteMessagesByContextId,
	getMessagesByContextId,
} from "./messages";
import { runMigrations } from "./schema";

describe("interview messages", () => {
	let db: Database.Database;
	let contextId: number;

	beforeEach(() => {
		db = new Database(":memory:");
		db.pragma("journal_mode = WAL");
		db.pragma("foreign_keys = ON");
		runMigrations(db);

		const ctx = createContext(db, {
			title: "Test",
			summary: "s",
			full_context_block: "c",
		});
		contextId = ctx.id;
	});

	afterEach(() => {
		db.close();
	});

	it("adds and retrieves a message", () => {
		const msg = addMessage(db, {
			context_id: contextId,
			role: "assistant",
			content: "What are you working on?",
			step_index: 0,
		});

		expect(msg.id).toBeDefined();
		expect(msg.role).toBe("assistant");
		expect(msg.step_index).toBe(0);
	});

	it("retrieves messages ordered by step_index", () => {
		addMessage(db, {
			context_id: contextId,
			role: "assistant",
			content: "Q1",
			step_index: 0,
		});
		addMessage(db, {
			context_id: contextId,
			role: "user",
			content: "A1",
			step_index: 0,
		});
		addMessage(db, {
			context_id: contextId,
			role: "assistant",
			content: "Q2",
			step_index: 1,
		});
		addMessage(db, {
			context_id: contextId,
			role: "user",
			content: "A2",
			step_index: 1,
		});

		const messages = getMessagesByContextId(db, contextId);
		expect(messages).toHaveLength(4);
		expect(messages[0].content).toBe("Q1");
		expect(messages[1].content).toBe("A1");
		expect(messages[2].content).toBe("Q2");
		expect(messages[3].content).toBe("A2");
	});

	it("deletes messages by context id", () => {
		addMessage(db, {
			context_id: contextId,
			role: "assistant",
			content: "Q1",
			step_index: 0,
		});
		addMessage(db, {
			context_id: contextId,
			role: "user",
			content: "A1",
			step_index: 0,
		});

		const deleted = deleteMessagesByContextId(db, contextId);
		expect(deleted).toBe(2);
		expect(getMessagesByContextId(db, contextId)).toHaveLength(0);
	});

	it("cascade deletes messages when context is deleted", () => {
		addMessage(db, {
			context_id: contextId,
			role: "assistant",
			content: "Q1",
			step_index: 0,
		});

		db.prepare("DELETE FROM contexts WHERE id = ?").run(contextId);
		expect(getMessagesByContextId(db, contextId)).toHaveLength(0);
	});
});
