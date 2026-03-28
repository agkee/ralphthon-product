import type Database from "better-sqlite3";

export interface InterviewMessage {
	id: number;
	context_id: number;
	role: "user" | "assistant" | "system";
	content: string;
	step_index: number;
	created_at: string;
}

export function addMessage(
	db: Database.Database,
	msg: Omit<InterviewMessage, "id" | "created_at">,
): InterviewMessage {
	const stmt = db.prepare(`
		INSERT INTO interview_messages (context_id, role, content, step_index)
		VALUES (?, ?, ?, ?)
	`);
	const result = stmt.run(
		msg.context_id,
		msg.role,
		msg.content,
		msg.step_index,
	);
	return db
		.prepare("SELECT * FROM interview_messages WHERE id = ?")
		.get(result.lastInsertRowid) as InterviewMessage;
}

export function getMessagesByContextId(
	db: Database.Database,
	contextId: number,
): InterviewMessage[] {
	return db
		.prepare(
			"SELECT * FROM interview_messages WHERE context_id = ? ORDER BY step_index ASC, id ASC",
		)
		.all(contextId) as InterviewMessage[];
}

export function deleteMessagesByContextId(
	db: Database.Database,
	contextId: number,
): number {
	const result = db
		.prepare("DELETE FROM interview_messages WHERE context_id = ?")
		.run(contextId);
	return result.changes;
}
