import { env } from "cloudflare:workers";
import {
	renderDashboardHtml,
	renderIconPng,
	renderManifest,
	renderServiceWorker,
	renderShareTargetHtml,
} from "./pwa.ts";

const MAX_BODY_BYTES = 32 * 1024;
const VALID_STATUSES = new Set(["unread", "downloaded", "processed", "archived"]);
const VALID_INTENTS = new Set(["apply", "learn", "skill", "idea"]);
const SUPPORTED_PLATFORMS = [
	"instagram",
	"youtube",
	"tiktok",
	"x",
	"linkedin",
	"threads",
	"reddit",
	"github",
	"article",
] as const;

const INSTAGRAM_SHARE_RE =
	/https?:\/\/(?:www\.|m\.)?(?:instagram\.com|instagr\.am)\/share\/(?:(reel|p|tv)\/)?([A-Za-z0-9_-]+)\/?[^\s]*/i;
const INSTAGRAM_RE =
	/https?:\/\/(?:www\.|m\.)?(?:instagram\.com|instagr\.am)\/(?:(?:[\w.-]+\/)?(?:reel|reels|p|tv)\/([A-Za-z0-9_-]+))\/?[^\s]*/i;
const YOUTUBE_SHORTS_RE =
	/https?:\/\/(?:www\.|m\.)?youtube\.com\/shorts\/([A-Za-z0-9_-]{6,20})[^\s]*/i;
const YOUTUBE_WATCH_RE =
	/https?:\/\/(?:www\.|m\.|music\.)?youtube\.com\/watch\?[^\s]*\bv=([A-Za-z0-9_-]{6,20})[^\s]*/i;
const YOUTUBE_ALT_RE =
	/https?:\/\/(?:www\.|m\.)?youtube\.com\/(?:live|embed)\/([A-Za-z0-9_-]{6,20})[^\s]*/i;
const YOUTU_BE_RE = /https?:\/\/(?:www\.)?youtu\.be\/([A-Za-z0-9_-]{6,20})[^\s]*/i;
const TIKTOK_FULL_RE =
	/https?:\/\/(?:www\.|m\.)?tiktok\.com\/(?:@[\w.-]+\/(?:video|photo)\/|v\/)(\d+)[^\s]*/i;
const TIKTOK_SHORT_RE =
	/https?:\/\/(?:(?:vm|vt)\.tiktok\.com|www\.tiktok\.com\/t|tiktok\.com\/t)\/([A-Za-z0-9_-]+)\/?[^\s]*/i;
const X_STATUS_RE =
	/https?:\/\/(?:www\.|mobile\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com|fixupx\.com|fixvx\.com)\/([A-Za-z0-9_]{1,30})\/status\/(\d+)[^\s]*/i;
const LINKEDIN_RE =
	/https?:\/\/(?:www\.|m\.)?linkedin\.com\/(?:posts\/([^\s/?#]+)|feed\/update\/(urn:li:[^\s/?#]+))[^\s]*/i;
const LINKEDIN_SHORT_RE = /https?:\/\/(?:www\.)?lnkd\.in\/([A-Za-z0-9_-]+)[^\s]*/i;
const THREADS_RE =
	/https?:\/\/(?:www\.|m\.)?threads\.(?:net|com)\/@([\w.-]+)\/post\/([A-Za-z0-9_-]+)\/?[^\s]*/i;
const REDDIT_FULL_RE =
	/https?:\/\/(?:www\.|old\.|m\.)?reddit\.com\/r\/([A-Za-z0-9_]+)\/(?:comments|s)\/([A-Za-z0-9_-]+)[^\s]*/i;
const REDDIT_SHORT_RE = /https?:\/\/(?:www\.)?redd\.it\/([A-Za-z0-9_-]+)[^\s]*/i;
const GITHUB_REPO_RE =
	/https?:\/\/(?:www\.)?github\.com\/([A-Za-z0-9_.-]+)\/([A-Za-z0-9_.-]+)(?:[/?#][^\s]*)?/i;
const GENERIC_HTTP_RE = /https?:\/\/[^\s<>"{}|\\^`[\]]+/i;
const TRAILING_PUNCT_RE = /[.,;:!?)\]}>"']+$/;

let schemaInitialized = false;

interface InboxRow {
	id: string;
	url: string;
	platform: string;
	media_id: string | null;
	target_agent: string;
	intent: string;
	note: string;
	source: string;
	status: string;
	uploader: string;
	caption: string;
	summary: string;
	key_points: string;
	project_applicability: string;
	extracted_resources: string;
	tags: string;
	starred: number;
	collection: string;
	created_at: string;
	updated_at: string;
}

interface CountRow {
	k: string;
	c: number;
}

interface ParsedMediaLink {
	canonicalUrl: string;
	platform: string;
	mediaId: string | null;
	remainingText: string;
}

class ResponseError extends Error {
	readonly status: number;

	constructor(status: number, message: string) {
		super(message);
		this.status = status;
	}
}

function stripTrailingPunct(value: string): string {
	return value.replace(TRAILING_PUNCT_RE, "");
}

function escapeLikePattern(value: string): string {
	return value
		.replaceAll("\\", String.raw`\\`)
		.replaceAll("%", String.raw`\%`)
		.replaceAll("_", String.raw`\_`);
}

function jsonResponse(data: unknown, status = 200): Response {
	return Response.json(data, {
		status,
		headers: {
			"Cache-Control": "no-store",
			"X-Content-Type-Options": "nosniff",
			"Cross-Origin-Resource-Policy": "same-origin",
		},
	});
}

function normalizeAgent(raw: string): string {
	const cleaned = raw
		.trim()
		.toLowerCase()
		.replaceAll(/[^a-z0-9_-]+/g, "-")
		.replaceAll(/^-+|-+$/g, "")
		.slice(0, 40);
	return cleaned || "all";
}

function normalizeIntent(raw: string): string {
	const cleaned = raw.trim().toLowerCase();
	return VALID_INTENTS.has(cleaned) ? cleaned : "apply";
}

function extractMediaLink(raw: string): ParsedMediaLink | null {
	const trimmed = raw.trim();

	const igShare = INSTAGRAM_SHARE_RE.exec(trimmed);
	if (igShare) {
		const matched = igShare[0];
		const kind = (igShare[1] ?? "").toLowerCase();
		const code = stripTrailingPunct(igShare[2]);
		const canonicalUrl = kind
			? `https://www.instagram.com/share/${kind}/${code}/`
			: `https://www.instagram.com/share/${code}/`;
		return {
			canonicalUrl,
			platform: "instagram",
			mediaId: code,
			remainingText: trimmed.replace(matched, "").trim(),
		};
	}

	const ig = INSTAGRAM_RE.exec(trimmed);
	if (ig) {
		const matched = ig[0];
		const code = stripTrailingPunct(ig[1]);
		const lower = matched.toLowerCase();
		const kind = lower.includes("/p/") ? "p" : lower.includes("/tv/") ? "tv" : "reel";
		return {
			canonicalUrl: `https://www.instagram.com/${kind}/${code}/`,
			platform: "instagram",
			mediaId: code,
			remainingText: trimmed.replace(matched, "").trim(),
		};
	}

	const ytShort = YOUTUBE_SHORTS_RE.exec(trimmed);
	if (ytShort) {
		const vid = stripTrailingPunct(ytShort[1]);
		return {
			canonicalUrl: `https://www.youtube.com/shorts/${vid}`,
			platform: "youtube",
			mediaId: vid,
			remainingText: trimmed.replace(ytShort[0], "").trim(),
		};
	}

	const ytWatch = YOUTUBE_WATCH_RE.exec(trimmed);
	if (ytWatch) {
		const vid = stripTrailingPunct(ytWatch[1]);
		return {
			canonicalUrl: `https://www.youtube.com/watch?v=${vid}`,
			platform: "youtube",
			mediaId: vid,
			remainingText: trimmed.replace(ytWatch[0], "").trim(),
		};
	}

	const ytAlt = YOUTUBE_ALT_RE.exec(trimmed);
	if (ytAlt) {
		const vid = stripTrailingPunct(ytAlt[1]);
		return {
			canonicalUrl: `https://www.youtube.com/watch?v=${vid}`,
			platform: "youtube",
			mediaId: vid,
			remainingText: trimmed.replace(ytAlt[0], "").trim(),
		};
	}

	const ytShortLink = YOUTU_BE_RE.exec(trimmed);
	if (ytShortLink) {
		const vid = stripTrailingPunct(ytShortLink[1]);
		return {
			canonicalUrl: `https://www.youtube.com/watch?v=${vid}`,
			platform: "youtube",
			mediaId: vid,
			remainingText: trimmed.replace(ytShortLink[0], "").trim(),
		};
	}

	const ttFull = TIKTOK_FULL_RE.exec(trimmed);
	if (ttFull) {
		const clean = stripTrailingPunct(ttFull[0].split("?")[0]);
		return {
			canonicalUrl: clean,
			platform: "tiktok",
			mediaId: ttFull[1],
			remainingText: trimmed.replace(ttFull[0], "").trim(),
		};
	}

	const ttShort = TIKTOK_SHORT_RE.exec(trimmed);
	if (ttShort) {
		const clean = stripTrailingPunct(ttShort[0].split("?")[0]);
		return {
			canonicalUrl: clean,
			platform: "tiktok",
			mediaId: stripTrailingPunct(ttShort[1]),
			remainingText: trimmed.replace(ttShort[0], "").trim(),
		};
	}

	const xMatch = X_STATUS_RE.exec(trimmed);
	if (xMatch) {
		return {
			canonicalUrl: `https://x.com/${xMatch[1]}/status/${xMatch[2]}`,
			platform: "x",
			mediaId: xMatch[2],
			remainingText: trimmed.replace(xMatch[0], "").trim(),
		};
	}

	const liMatch = LINKEDIN_RE.exec(trimmed);
	if (liMatch) {
		const clean = stripTrailingPunct(liMatch[0].split("?")[0]);
		const rawId = liMatch[1] ?? liMatch[2] ?? null;
		return {
			canonicalUrl: clean,
			platform: "linkedin",
			mediaId: rawId ? stripTrailingPunct(rawId) : null,
			remainingText: trimmed.replace(liMatch[0], "").trim(),
		};
	}

	const liShort = LINKEDIN_SHORT_RE.exec(trimmed);
	if (liShort) {
		const code = stripTrailingPunct(liShort[1]);
		return {
			canonicalUrl: `https://lnkd.in/${code}`,
			platform: "linkedin",
			mediaId: code,
			remainingText: trimmed.replace(liShort[0], "").trim(),
		};
	}

	const threadsMatch = THREADS_RE.exec(trimmed);
	if (threadsMatch) {
		const user = threadsMatch[1];
		const code = stripTrailingPunct(threadsMatch[2]);
		return {
			canonicalUrl: `https://www.threads.net/@${user}/post/${code}`,
			platform: "threads",
			mediaId: code,
			remainingText: trimmed.replace(threadsMatch[0], "").trim(),
		};
	}

	const redditFull = REDDIT_FULL_RE.exec(trimmed);
	if (redditFull) {
		const clean = stripTrailingPunct(redditFull[0].split("?")[0]);
		return {
			canonicalUrl: clean,
			platform: "reddit",
			mediaId: stripTrailingPunct(redditFull[2]),
			remainingText: trimmed.replace(redditFull[0], "").trim(),
		};
	}

	const redditShort = REDDIT_SHORT_RE.exec(trimmed);
	if (redditShort) {
		const rid = stripTrailingPunct(redditShort[1]);
		return {
			canonicalUrl: `https://redd.it/${rid}`,
			platform: "reddit",
			mediaId: rid,
			remainingText: trimmed.replace(redditShort[0], "").trim(),
		};
	}

	const ghMatch = GITHUB_REPO_RE.exec(trimmed);
	if (ghMatch) {
		const owner = stripTrailingPunct(ghMatch[1]);
		const repo = stripTrailingPunct(ghMatch[2]).replace(/\.git$/i, "");
		const ignored = new Set([
			"topics",
			"search",
			"explore",
			"settings",
			"orgs",
			"features",
			"marketplace",
			"sponsors",
		]);
		if (!ignored.has(owner.toLowerCase())) {
			return {
				canonicalUrl: `https://github.com/${owner}/${repo}`,
				platform: "github",
				mediaId: `${owner}_${repo}`,
				remainingText: trimmed.replace(ghMatch[0], "").trim(),
			};
		}
	}

	const generic = GENERIC_HTTP_RE.exec(trimmed);
	if (generic) {
		const clean = stripTrailingPunct(generic[0]);
		return {
			canonicalUrl: clean,
			platform: "article",
			mediaId: null,
			remainingText: trimmed.replace(generic[0], "").trim(),
		};
	}

	return null;
}

async function verifyBearerToken(request: Request, expectedToken: string): Promise<boolean> {
	if (!expectedToken) {
		return false;
	}
	const authHeader = request.headers.get("Authorization") ?? "";
	const customHeader = request.headers.get("X-Inbox-Token") ?? "";
	let provided = "";
	if (authHeader.toLowerCase().startsWith("bearer ")) {
		provided = authHeader.slice(7).trim();
	} else if (customHeader.trim()) {
		provided = customHeader.trim();
	}
	if (!provided) {
		return false;
	}

	const encoder = new TextEncoder();
	const [providedHash, expectedHash] = await Promise.all([
		crypto.subtle.digest("SHA-256", encoder.encode(provided)),
		crypto.subtle.digest("SHA-256", encoder.encode(expectedToken)),
	]);
	return crypto.subtle.timingSafeEqual(providedHash, expectedHash);
}

let schemaInitPromise: Promise<void> | null = null;

async function _runEnsureSchema(db: D1Database): Promise<void> {
	await db.batch([
		db.prepare(`
			CREATE TABLE IF NOT EXISTS inbox_items (
				id TEXT PRIMARY KEY,
				url TEXT NOT NULL,
				platform TEXT NOT NULL DEFAULT 'other',
				media_id TEXT,
				target_agent TEXT NOT NULL DEFAULT 'all',
				intent TEXT NOT NULL DEFAULT 'apply',
				note TEXT NOT NULL DEFAULT '',
				source TEXT NOT NULL DEFAULT 'phone',
				status TEXT NOT NULL DEFAULT 'unread',
				uploader TEXT NOT NULL DEFAULT '',
				caption TEXT NOT NULL DEFAULT '',
				summary TEXT NOT NULL DEFAULT '',
				key_points TEXT NOT NULL DEFAULT '',
				project_applicability TEXT NOT NULL DEFAULT '',
				extracted_resources TEXT NOT NULL DEFAULT '{}',
				tags TEXT NOT NULL DEFAULT '',
				starred INTEGER NOT NULL DEFAULT 0,
				collection TEXT NOT NULL DEFAULT '',
				created_at TEXT NOT NULL,
				updated_at TEXT NOT NULL
			)
		`),
		db.prepare(
			"CREATE INDEX IF NOT EXISTS idx_inbox_status_agent_created ON inbox_items (status, target_agent, created_at DESC)",
		),
		db.prepare(
			"CREATE INDEX IF NOT EXISTS idx_inbox_platform_media ON inbox_items (platform, media_id)",
		),
	]);
	const info = await db.prepare("PRAGMA table_info(inbox_items)").all<{ name: string }>();
	const colNames = new Set(info.results.map((r) => r.name));
	const alters: Array<D1PreparedStatement> = [];
	if (!colNames.has("key_points")) {
		alters.push(
			db.prepare("ALTER TABLE inbox_items ADD COLUMN key_points TEXT NOT NULL DEFAULT ''"),
		);
	}
	if (!colNames.has("project_applicability")) {
		alters.push(
			db.prepare(
				"ALTER TABLE inbox_items ADD COLUMN project_applicability TEXT NOT NULL DEFAULT ''",
			),
		);
	}
	if (!colNames.has("extracted_resources")) {
		alters.push(
			db.prepare(
				"ALTER TABLE inbox_items ADD COLUMN extracted_resources TEXT NOT NULL DEFAULT '{}'",
			),
		);
	}
	if (!colNames.has("starred")) {
		alters.push(
			db.prepare("ALTER TABLE inbox_items ADD COLUMN starred INTEGER NOT NULL DEFAULT 0"),
		);
	}
	if (!colNames.has("collection")) {
		alters.push(
			db.prepare("ALTER TABLE inbox_items ADD COLUMN collection TEXT NOT NULL DEFAULT ''"),
		);
	}
	if (alters.length > 0) {
		try {
			await db.batch(alters);
		} catch (error) {
			const msg =
				error instanceof Error ? error.message.toLowerCase() : String(error).toLowerCase();
			if (!msg.includes("duplicate column")) {
				throw error;
			}
		}
	}
	schemaInitialized = true;
}

async function ensureSchema(db: D1Database, force = false): Promise<void> {
	if (schemaInitialized && !force) {
		return;
	}
	if (force) {
		schemaInitPromise = null;
	}
	if (!schemaInitPromise) {
		schemaInitPromise = _runEnsureSchema(db).finally(() => {
			if (!schemaInitialized) {
				schemaInitPromise = null;
			}
		});
	}
	await schemaInitPromise;
}

async function runWithSchema<T>(db: D1Database, fn: () => Promise<T>): Promise<T> {
	await ensureSchema(db);
	try {
		return await fn();
	} catch (error) {
		const msg = error instanceof Error ? error.message : String(error);
		if (msg.toLowerCase().includes("no such table")) {
			schemaInitialized = false;
			await ensureSchema(db, true);
			return await fn();
		}
		throw error;
	}
}

function parseJsonObject(bodyText: string): object {
	let parsed: unknown;
	try {
		parsed = JSON.parse(bodyText);
	} catch {
		throw new ResponseError(400, "Invalid JSON body");
	}
	if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
		throw new ResponseError(400, "JSON body must be an object");
	}
	return parsed;
}

function getStringField(obj: object, key: string): string | undefined {
	if (!Object.hasOwn(obj, key)) {
		return undefined;
	}
	const descriptor = Object.getOwnPropertyDescriptor(obj, key);
	return typeof descriptor?.value === "string" ? descriptor.value : undefined;
}

function getBooleanField(obj: object, key: string): boolean | undefined {
	if (!Object.hasOwn(obj, key)) {
		return undefined;
	}
	const descriptor = Object.getOwnPropertyDescriptor(obj, key);
	if (typeof descriptor?.value === "boolean") {
		return descriptor.value;
	}
	if (typeof descriptor?.value === "number") {
		return descriptor.value !== 0;
	}
	return undefined;
}

function getObjectJsonField(obj: object, key: string, maxChars: number): string | undefined {
	if (!Object.hasOwn(obj, key)) {
		return undefined;
	}
	const descriptor = Object.getOwnPropertyDescriptor(obj, key);
	const val: unknown = descriptor?.value;
	if (typeof val === "string") {
		try {
			const parsed: unknown = JSON.parse(val);
			if (typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)) {
				const serialized = JSON.stringify(parsed);
				return serialized.length <= maxChars ? serialized : "{}";
			}
		} catch {
			return undefined;
		}
		return undefined;
	}
	if (typeof val === "object" && val !== null && !Array.isArray(val)) {
		const serialized = JSON.stringify(val);
		if (serialized.length <= maxChars) {
			return serialized;
		}
		const compact: Record<string, Array<string>> = {};
		for (const [k, rawList] of Object.entries(val)) {
			if (Array.isArray(rawList)) {
				compact[k] = rawList
					.filter((item): item is string => typeof item === "string")
					.slice(0, 6)
					.map((s) => s.slice(0, 140));
			}
		}
		const compactJson = JSON.stringify(compact);
		return compactJson.length <= maxChars ? compactJson : "{}";
	}
	return undefined;
}

async function readBoundedText(request: Request): Promise<string> {
	const contentLength = request.headers.get("Content-Length");
	if (contentLength && Number(contentLength) > MAX_BODY_BYTES) {
		throw new ResponseError(413, "Payload too large (max 32 KB)");
	}
	const reader = request.body?.getReader();
	if (!reader) {
		return "";
	}
	const chunks: Array<Uint8Array> = [];
	let total = 0;
	while (true) {
		const step = await reader.read();
		if (step.done) {
			break;
		}
		const chunk: unknown = step.value;
		if (ArrayBuffer.isView(chunk)) {
			const bytes = new Uint8Array(chunk.buffer, chunk.byteOffset, chunk.byteLength);
			total += bytes.byteLength;
			if (total > MAX_BODY_BYTES) {
				await reader.cancel();
				throw new ResponseError(413, "Payload too large (max 32 KB)");
			}
			chunks.push(bytes);
		}
	}
	const combined = new Uint8Array(total);
	let offset = 0;
	for (const chunk of chunks) {
		combined.set(chunk, offset);
		offset += chunk.byteLength;
	}
	return new TextDecoder().decode(combined);
}

interface ParsedIngestPayload {
	rawUrlText: string;
	note: string;
	source: string;
	targetAgent: string;
	intent: string;
	collection: string;
	starred: boolean;
}

async function parseIngestPayload(request: Request, requestUrl: URL): Promise<ParsedIngestPayload> {
	const queryUrl = requestUrl.searchParams.get("url") ?? "";
	const queryNote = requestUrl.searchParams.get("note") ?? "";
	const querySource = requestUrl.searchParams.get("source") ?? "";
	const queryAgent =
		requestUrl.searchParams.get("agent") ?? requestUrl.searchParams.get("target_agent") ?? "";
	const queryIntent = requestUrl.searchParams.get("intent") ?? "";
	const queryCollection = requestUrl.searchParams.get("collection") ?? "";
	const queryStarred = requestUrl.searchParams.get("starred") === "true";

	const contentType = (request.headers.get("Content-Type") ?? "").toLowerCase();
	const bodyText = await readBoundedText(request);

	if (contentType.includes("application/json") && bodyText.trim()) {
		const parsed = parseJsonObject(bodyText);
		return {
			rawUrlText: getStringField(parsed, "url") ?? getStringField(parsed, "text") ?? queryUrl,
			note: getStringField(parsed, "note") ?? queryNote,
			source: getStringField(parsed, "source") ?? (querySource || "phone"),
			targetAgent: normalizeAgent(
				getStringField(parsed, "target_agent") ?? getStringField(parsed, "agent") ?? queryAgent,
			),
			intent: normalizeIntent(getStringField(parsed, "intent") ?? queryIntent),
			collection: (getStringField(parsed, "collection") ?? queryCollection).trim().slice(0, 64),
			starred: getBooleanField(parsed, "starred") ?? queryStarred,
		};
	}

	if (contentType.includes("application/x-www-form-urlencoded") && bodyText.trim()) {
		const params = new URLSearchParams(bodyText);
		return {
			rawUrlText: params.get("url") ?? params.get("text") ?? queryUrl,
			note: params.get("note") ?? queryNote,
			source: params.get("source") ?? (querySource || "phone"),
			targetAgent: normalizeAgent(params.get("target_agent") ?? params.get("agent") ?? queryAgent),
			intent: normalizeIntent(params.get("intent") ?? queryIntent),
			collection: (params.get("collection") ?? queryCollection).trim().slice(0, 64),
			starred: params.get("starred") === "true" || queryStarred,
		};
	}

	return {
		rawUrlText: bodyText.trim() || queryUrl,
		note: queryNote,
		source: querySource || "phone",
		targetAgent: normalizeAgent(queryAgent),
		intent: normalizeIntent(queryIntent),
		collection: queryCollection.trim().slice(0, 64),
		starred: queryStarred,
	};
}

async function handleCreateInbox(request: Request, requestUrl: URL): Promise<Response> {
	const payload = await parseIngestPayload(request, requestUrl);
	const parsedLink = extractMediaLink(payload.rawUrlText);
	if (!parsedLink) {
		return jsonResponse(
			{
				error: "Valid video, repo, or article URL not found in request",
				supported_platforms: SUPPORTED_PLATFORMS,
			},
			400,
		);
	}

	const note = (payload.note || parsedLink.remainingText).slice(0, 2000).trim();
	const source = (payload.source || "phone").slice(0, 64).trim();
	const now = new Date().toISOString();

	return await runWithSchema(env.DB, async () => {
		// Deduplicate if the same media item is already waiting unread for the same target_agent
		if (parsedLink.mediaId) {
			const existing = await env.DB.prepare(
				`SELECT * FROM inbox_items
				 WHERE platform = ? AND media_id = ? AND target_agent = ? AND status = 'unread'
				 LIMIT 1`,
			)
				.bind(parsedLink.platform, parsedLink.mediaId, payload.targetAgent)
				.first<InboxRow>();

			if (existing) {
				const updatedNote = note || existing.note;
				const updatedCollection = payload.collection || existing.collection;
				const updatedStarred = payload.starred ? 1 : existing.starred;
				const updated = await env.DB.prepare(
					"UPDATE inbox_items SET note = ?, intent = ?, source = ?, collection = ?, starred = ?, updated_at = ? WHERE id = ? RETURNING *",
				)
					.bind(
						updatedNote,
						payload.intent,
						source,
						updatedCollection,
						updatedStarred,
						now,
						existing.id,
					)
					.first<InboxRow>();
				return jsonResponse({ ok: true, deduplicated: true, item: updated }, 200);
			}
		}

		const id = crypto.randomUUID();
		const created = await env.DB.prepare(
			`INSERT INTO inbox_items (
				id, url, platform, media_id, target_agent, intent, note, source, collection, starred, status, created_at, updated_at
			) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unread', ?, ?)
			RETURNING *`,
		)
			.bind(
				id,
				parsedLink.canonicalUrl,
				parsedLink.platform,
				parsedLink.mediaId,
				payload.targetAgent,
				payload.intent,
				note,
				source,
				payload.collection,
				payload.starred ? 1 : 0,
				now,
				now,
			)
			.first<InboxRow>();

		console.log(
			JSON.stringify({
				message: "media_enqueued",
				id,
				platform: parsedLink.platform,
				target_agent: payload.targetAgent,
				intent: payload.intent,
				source,
			}),
		);

		return jsonResponse({ ok: true, deduplicated: false, item: created }, 201);
	});
}

async function handleInboxStats(): Promise<Response> {
	return await runWithSchema(env.DB, async () => {
		const [statusRes, platformRes, agentRes, collectionRes, starredRes] =
			await env.DB.batch<CountRow>([
				env.DB.prepare("SELECT status AS k, COUNT(*) AS c FROM inbox_items GROUP BY status"),
				env.DB.prepare("SELECT platform AS k, COUNT(*) AS c FROM inbox_items GROUP BY platform"),
				env.DB.prepare(
					"SELECT target_agent AS k, COUNT(*) AS c FROM inbox_items GROUP BY target_agent",
				),
				env.DB.prepare(
					"SELECT collection AS k, COUNT(*) AS c FROM inbox_items WHERE TRIM(collection) != '' GROUP BY collection",
				),
				env.DB.prepare("SELECT 'starred' AS k, COUNT(*) AS c FROM inbox_items WHERE starred = 1"),
			]);

		const byStatus: Record<string, number> = {
			unread: 0,
			downloaded: 0,
			processed: 0,
			archived: 0,
		};
		let total = 0;
		for (const row of statusRes.results) {
			const count = Number(row.c) || 0;
			byStatus[row.k] = count;
			total += count;
		}

		const byPlatform: Record<string, number> = {};
		for (const row of platformRes.results) {
			byPlatform[row.k] = Number(row.c) || 0;
		}

		const byAgent: Record<string, number> = {};
		for (const row of agentRes.results) {
			byAgent[row.k] = Number(row.c) || 0;
		}

		const byCollection: Record<string, number> = {};
		for (const row of collectionRes.results) {
			byCollection[row.k] = Number(row.c) || 0;
		}

		const starredCount = Number(starredRes.results[0]?.c ?? 0);

		return jsonResponse({
			total,
			unread: byStatus.unread ?? 0,
			starred: starredCount,
			by_status: byStatus,
			by_platform: byPlatform,
			by_agent: byAgent,
			by_collection: byCollection,
		});
	});
}

async function handleListInbox(requestUrl: URL): Promise<Response> {
	const statusParam = (requestUrl.searchParams.get("status") ?? "").trim().toLowerCase();
	const agentParam = (requestUrl.searchParams.get("agent") ?? "").trim().toLowerCase();
	const agentExact = requestUrl.searchParams.get("agent_exact") === "true";
	const platformParam = (requestUrl.searchParams.get("platform") ?? "").trim().toLowerCase();
	const collectionParam = (requestUrl.searchParams.get("collection") ?? "").trim().slice(0, 64);
	const starredParam = requestUrl.searchParams.get("starred") === "true";
	const queryParam = (requestUrl.searchParams.get("q") ?? "").trim().slice(0, 120);
	const limitRaw = Number(requestUrl.searchParams.get("limit") ?? "20");
	const limit = Number.isFinite(limitRaw) ? Math.max(1, Math.min(Math.trunc(limitRaw), 100)) : 20;

	const clauses: Array<string> = [];
	const params: Array<string | number> = [];

	if (statusParam && statusParam !== "all") {
		if (!VALID_STATUSES.has(statusParam)) {
			return jsonResponse(
				{
					error: `Invalid status '${statusParam}'. Use unread, downloaded, processed, archived, or all.`,
				},
				400,
			);
		}
		clauses.push("status = ?");
		params.push(statusParam);
	}

	if (agentParam && agentParam !== "all") {
		const normalized = normalizeAgent(agentParam);
		if (agentExact) {
			clauses.push("target_agent = ?");
			params.push(normalized);
		} else {
			clauses.push("(target_agent = ? OR target_agent = 'all')");
			params.push(normalized);
		}
	}

	if (platformParam && platformParam !== "all") {
		clauses.push("platform = ?");
		params.push(platformParam);
	}

	if (starredParam) {
		clauses.push("starred = 1");
	}

	if (collectionParam && collectionParam.toLowerCase() !== "all") {
		clauses.push("LOWER(collection) = ?");
		params.push(collectionParam.toLowerCase());
	}

	if (queryParam) {
		const likePattern = `%${escapeLikePattern(queryParam.toLowerCase())}%`;
		clauses.push(
			`(LOWER(url) LIKE ? ESCAPE '\\' OR LOWER(note) LIKE ? ESCAPE '\\' OR LOWER(uploader) LIKE ? ESCAPE '\\' OR LOWER(caption) LIKE ? ESCAPE '\\' OR LOWER(summary) LIKE ? ESCAPE '\\' OR LOWER(key_points) LIKE ? ESCAPE '\\' OR LOWER(project_applicability) LIKE ? ESCAPE '\\' OR LOWER(tags) LIKE ? ESCAPE '\\' OR LOWER(collection) LIKE ? ESCAPE '\\')`,
		);
		params.push(
			likePattern,
			likePattern,
			likePattern,
			likePattern,
			likePattern,
			likePattern,
			likePattern,
			likePattern,
			likePattern,
		);
	}

	const whereClause = clauses.length > 0 ? `WHERE ${clauses.join(" AND ")}` : "";
	params.push(limit);

	return await runWithSchema(env.DB, async () => {
		const result = await env.DB.prepare(
			`SELECT * FROM inbox_items ${whereClause} ORDER BY starred DESC, created_at DESC LIMIT ?`,
		)
			.bind(...params)
			.all<InboxRow>();

		return jsonResponse({
			count: result.results.length,
			items: result.results,
		});
	});
}

async function handleGetInboxItem(id: string): Promise<Response> {
	return await runWithSchema(env.DB, async () => {
		const item = await env.DB.prepare("SELECT * FROM inbox_items WHERE id = ?")
			.bind(id)
			.first<InboxRow>();
		if (!item) {
			return jsonResponse({ error: "Inbox item not found" }, 404);
		}
		return jsonResponse({ item });
	});
}

async function handleUpdateInboxItem(id: string, request: Request): Promise<Response> {
	const bodyText = await readBoundedText(request);
	const parsed = bodyText.trim() ? parseJsonObject(bodyText) : {};

	return await runWithSchema(env.DB, async () => {
		const existing = await env.DB.prepare("SELECT * FROM inbox_items WHERE id = ?")
			.bind(id)
			.first<InboxRow>();
		if (!existing) {
			return jsonResponse({ error: "Inbox item not found" }, 404);
		}

		const statusInput = getStringField(parsed, "status");
		const nextStatus =
			statusInput !== undefined ? statusInput.trim().toLowerCase() : existing.status;
		if (!VALID_STATUSES.has(nextStatus)) {
			return jsonResponse({ error: `Invalid status '${nextStatus}'` }, 400);
		}

		const agentInput = getStringField(parsed, "target_agent") ?? getStringField(parsed, "agent");
		const nextAgent = agentInput !== undefined ? normalizeAgent(agentInput) : existing.target_agent;
		const intentInput = getStringField(parsed, "intent");
		const nextIntent = intentInput !== undefined ? normalizeIntent(intentInput) : existing.intent;
		const nextNote = (getStringField(parsed, "note") ?? existing.note).slice(0, 2000);
		const nextUploader = (getStringField(parsed, "uploader") ?? existing.uploader).slice(0, 200);
		const nextCaption = (getStringField(parsed, "caption") ?? existing.caption).slice(0, 4000);
		const nextSummary = (getStringField(parsed, "summary") ?? existing.summary).slice(0, 4000);
		const nextKeyPoints = (getStringField(parsed, "key_points") ?? existing.key_points).slice(
			0,
			4000,
		);
		const nextApplicability = (
			getStringField(parsed, "project_applicability") ?? existing.project_applicability
		).slice(0, 4000);
		const nextResources =
			getObjectJsonField(parsed, "extracted_resources", 8000) ?? existing.extracted_resources;
		const nextTags = (getStringField(parsed, "tags") ?? existing.tags).slice(0, 500);
		const starredInput = getBooleanField(parsed, "starred");
		const nextStarred = starredInput !== undefined ? (starredInput ? 1 : 0) : existing.starred;
		const collectionInput = getStringField(parsed, "collection");
		const nextCollection =
			collectionInput !== undefined ? collectionInput.trim().slice(0, 64) : existing.collection;
		const now = new Date().toISOString();

		const updated = await env.DB.prepare(
			`UPDATE inbox_items
			 SET status = ?, target_agent = ?, intent = ?, note = ?, uploader = ?, caption = ?, summary = ?, key_points = ?, project_applicability = ?, extracted_resources = ?, tags = ?, starred = ?, collection = ?, updated_at = ?
			 WHERE id = ?
			 RETURNING *`,
		)
			.bind(
				nextStatus,
				nextAgent,
				nextIntent,
				nextNote,
				nextUploader,
				nextCaption,
				nextSummary,
				nextKeyPoints,
				nextApplicability,
				nextResources,
				nextTags,
				nextStarred,
				nextCollection,
				now,
				id,
			)
			.first<InboxRow>();

		return jsonResponse({ ok: true, item: updated });
	});
}

async function handleDeleteInboxItem(id: string): Promise<Response> {
	return await runWithSchema(env.DB, async () => {
		const res = await env.DB.prepare("DELETE FROM inbox_items WHERE id = ?").bind(id).run();
		const deleted = (res.meta.changes ?? 0) > 0;
		if (!deleted) {
			return jsonResponse({ deleted: false, error: "Inbox item not found" }, 404);
		}
		return jsonResponse({ deleted: true, id });
	});
}

async function handleClearInbox(requestUrl: URL): Promise<Response> {
	if (requestUrl.searchParams.get("confirm") !== "true") {
		return jsonResponse({ error: "Pass ?confirm=true to confirm clearing inbox items." }, 400);
	}
	const statusParam = (requestUrl.searchParams.get("status") ?? "").trim().toLowerCase();
	return await runWithSchema(env.DB, async () => {
		if (statusParam && statusParam !== "all") {
			if (!VALID_STATUSES.has(statusParam)) {
				return jsonResponse(
					{
						error: `Invalid status '${statusParam}'. Use unread, downloaded, processed, archived, or all.`,
					},
					400,
				);
			}
			const res = await env.DB.prepare("DELETE FROM inbox_items WHERE status = ?")
				.bind(statusParam)
				.run();
			return jsonResponse({
				cleared: true,
				status_filter: statusParam,
				deleted_count: res.meta.changes ?? 0,
			});
		}
		const res = await env.DB.prepare("DELETE FROM inbox_items").run();
		return jsonResponse({
			cleared: true,
			status_filter: "all",
			deleted_count: res.meta.changes ?? 0,
		});
	});
}

export default {
	async fetch(request: Request): Promise<Response> {
		const url = new URL(request.url);
		try {
			if (request.method === "GET") {
				if (url.pathname === "/") {
					return renderDashboardHtml();
				}
				if (url.pathname === "/share" || url.pathname === "/share/") {
					return renderShareTargetHtml();
				}
				if (url.pathname === "/manifest.webmanifest") {
					return renderManifest();
				}
				if (url.pathname === "/sw.js") {
					return renderServiceWorker();
				}
				if (url.pathname === "/icon-192.png") {
					return renderIconPng(192);
				}
				if (url.pathname === "/icon-512.png") {
					return renderIconPng(512);
				}
				if (url.pathname === "/health") {
					return jsonResponse({
						ok: true,
						service: "send-to-agent-inbox",
						pwa_share_target: true,
						supported_platforms: SUPPORTED_PLATFORMS,
						timestamp: new Date().toISOString(),
					});
				}
			}

			const authorized = await verifyBearerToken(request, env.INGEST_TOKEN);
			if (!authorized) {
				return jsonResponse({ error: "Unauthorized" }, 401);
			}

			if (url.pathname === "/inbox/stats" || url.pathname === "/inbox/stats/") {
				if (request.method === "GET") {
					return await handleInboxStats();
				}
				return jsonResponse({ error: "Method not allowed" }, 405);
			}

			if (url.pathname === "/inbox" || url.pathname === "/inbox/") {
				if (request.method === "POST") {
					return await handleCreateInbox(request, url);
				}
				if (request.method === "GET") {
					return await handleListInbox(url);
				}
				if (request.method === "DELETE") {
					return await handleClearInbox(url);
				}
				return jsonResponse({ error: "Method not allowed" }, 405);
			}

			const itemMatch = /^\/inbox\/([A-Za-z0-9-]+)$/.exec(url.pathname);
			if (itemMatch) {
				const id = itemMatch[1];
				if (request.method === "GET") {
					return await handleGetInboxItem(id);
				}
				if (request.method === "PATCH") {
					return await handleUpdateInboxItem(id, request);
				}
				if (request.method === "DELETE") {
					return await handleDeleteInboxItem(id);
				}
				return jsonResponse({ error: "Method not allowed" }, 405);
			}

			return jsonResponse({ error: "Not found" }, 404);
		} catch (error) {
			if (error instanceof ResponseError) {
				return jsonResponse({ error: error.message }, error.status);
			}
			const message = error instanceof Error ? error.message : String(error);
			console.error(
				JSON.stringify({
					message: "unhandled_worker_error",
					method: request.method,
					path: url.pathname,
					error: message,
				}),
			);
			return jsonResponse({ error: "Internal server error" }, 500);
		}
	},
} satisfies ExportedHandler;
