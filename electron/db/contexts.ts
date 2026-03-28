import type Database from "better-sqlite3";

export interface Context {
	id: number;
	number: number;
	title: string;
	summary: string;
	how_asterisk_writes_for_you: string | null;
	full_context_block: string;
	dimensions_json: string | null;
	key_signals_json: string | null;
	status: "interviewing" | "synthesizing" | "complete";
	created_at: string;
	updated_at: string;
}

export type NewContext = Pick<
	Context,
	"title" | "summary" | "full_context_block"
> &
	Partial<
		Pick<
			Context,
			| "how_asterisk_writes_for_you"
			| "dimensions_json"
			| "key_signals_json"
			| "status"
		>
	>;

export function getNextContextNumber(db: Database.Database): number {
	const row = db
		.prepare("SELECT MAX(number) as max_num FROM contexts")
		.get() as { max_num: number | null };
	return (row.max_num ?? 0) + 1;
}

export function createContext(db: Database.Database, ctx: NewContext): Context {
	const number = getNextContextNumber(db);
	const stmt = db.prepare(`
		INSERT INTO contexts (number, title, summary, full_context_block, how_asterisk_writes_for_you, dimensions_json, key_signals_json, status)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?)
	`);
	const result = stmt.run(
		number,
		ctx.title,
		ctx.summary,
		ctx.full_context_block,
		ctx.how_asterisk_writes_for_you ?? null,
		ctx.dimensions_json ?? null,
		ctx.key_signals_json ?? null,
		ctx.status ?? "interviewing",
	);
	return getContextById(db, result.lastInsertRowid as number) as Context;
}

export function getContextById(
	db: Database.Database,
	id: number,
): Context | undefined {
	return db.prepare("SELECT * FROM contexts WHERE id = ?").get(id) as
		| Context
		| undefined;
}

export function getAllContexts(db: Database.Database): Context[] {
	return db
		.prepare("SELECT * FROM contexts ORDER BY number ASC")
		.all() as Context[];
}

export function updateContext(
	db: Database.Database,
	id: number,
	updates: Partial<Omit<Context, "id" | "created_at">>,
): Context | undefined {
	const fields: string[] = [];
	const values: unknown[] = [];

	for (const [key, value] of Object.entries(updates)) {
		if (key === "id" || key === "created_at") continue;
		fields.push(`${key} = ?`);
		values.push(value);
	}

	if (fields.length === 0) return getContextById(db, id);

	fields.push("updated_at = datetime('now')");
	values.push(id);

	db.prepare(`UPDATE contexts SET ${fields.join(", ")} WHERE id = ?`).run(
		...values,
	);
	return getContextById(db, id);
}

export function deleteContext(db: Database.Database, id: number): boolean {
	const result = db.prepare("DELETE FROM contexts WHERE id = ?").run(id);
	return result.changes > 0;
}
