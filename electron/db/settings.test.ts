import { describe, expect, it } from "vitest";
import { openMemoryDatabase } from "./connection";
import { runMigrations } from "./schema";
import { getSetting, setSetting } from "./settings";

function createTestDb() {
	const db = openMemoryDatabase();
	runMigrations(db);
	return db;
}

describe("settings", () => {
	it("returns null for missing key", () => {
		const db = createTestDb();
		expect(getSetting(db, "nonexistent")).toBeNull();
		db.close();
	});

	it("sets and gets a setting", () => {
		const db = createTestDb();
		setSetting(db, "test_key", "test_value");
		expect(getSetting(db, "test_key")).toBe("test_value");
		db.close();
	});

	it("upserts existing setting", () => {
		const db = createTestDb();
		setSetting(db, "key", "value1");
		setSetting(db, "key", "value2");
		expect(getSetting(db, "key")).toBe("value2");
		db.close();
	});

	it("handles onboarding_complete flag", () => {
		const db = createTestDb();
		expect(getSetting(db, "onboarding_complete")).toBeNull();
		setSetting(db, "onboarding_complete", "true");
		expect(getSetting(db, "onboarding_complete")).toBe("true");
		db.close();
	});
});
