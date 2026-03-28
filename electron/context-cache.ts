import type Database from "better-sqlite3";
import { type Context, getAllContexts, getContextById } from "./db/contexts";

let cachedContexts: Context[] | null = null;

export function populateCache(db: Database.Database): void {
	cachedContexts = getAllContexts(db);
}

export function getCachedContexts(): Context[] | null {
	return cachedContexts;
}

export function invalidateCache(db: Database.Database): void {
	cachedContexts = getAllContexts(db);
}

export function getCachedContextById(id: number): Context | undefined {
	if (!cachedContexts) return undefined;
	return cachedContexts.find((c) => c.id === id);
}

export function clearCache(): void {
	cachedContexts = null;
}
