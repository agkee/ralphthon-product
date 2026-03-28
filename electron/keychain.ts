import keytar from "keytar";

const SERVICE_NAME = "com.asterisk.app";
const ACCOUNT_NAME = "openai_api_key";

export async function getApiKey(): Promise<string | null> {
	return keytar.getPassword(SERVICE_NAME, ACCOUNT_NAME);
}

export async function setApiKey(key: string): Promise<void> {
	await keytar.setPassword(SERVICE_NAME, ACCOUNT_NAME, key);
}

export async function deleteApiKey(): Promise<void> {
	await keytar.deletePassword(SERVICE_NAME, ACCOUNT_NAME);
}
