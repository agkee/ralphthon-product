import path from "node:path";
import Database from "better-sqlite3";
import { app } from "electron";

let db: Database.Database | null = null;

export function getDb(): Database.Database {
	if (!db) {
		throw new Error("Database not initialized. Call openDatabase() first.");
	}
	return db;
}

export function openDatabase(dbPath?: string): Database.Database {
	if (db) return db;

	const resolvedPath =
		dbPath ?? path.join(app.getPath("userData"), "asterisk.db");
	db = new Database(resolvedPath);
	db.pragma("journal_mode = WAL");
	db.pragma("foreign_keys = ON");
	return db;
}

export function openMemoryDatabase(): Database.Database {
	const memDb = new Database(":memory:");
	memDb.pragma("journal_mode = WAL");
	memDb.pragma("foreign_keys = ON");
	return memDb;
}

export function closeDatabase(): void {
	if (db) {
		db.close();
		db = null;
	}
}
