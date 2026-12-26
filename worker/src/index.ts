import { env } from "cloudflare:workers";

const MAX_BODY_BYTES = 32 * 1024;
const VALID_STATUSES = new Set(["unread", "downloaded", "processed", "archived"]);
const VALID_INTENTS = new Set(["apply", "learn", "skill", "idea"]);

const INSTAGRAM_RE =
	/https?:\/\/(?:www\.|m\.)?(?:instagram\.com|instagr\.am)\/(?:(?:[\w.-]+\/)?(?:reel|reels|p|tv)\/([A-Za-z0-9_-]+))\/?[^\s]*/i;
const YOUTUBE_SHORTS_RE =
	/https?:\/\/(?:www\.|m\.)?youtube\.com\/shorts\/([A-Za-z0-9_-]{6,20})[^\s]*/i;
const YOUTUBE_WATCH_RE =
	/https?:\/\/(?:www\.|m\.)?youtube\.com\/watch\?[^\s]*\bv=([A-Za-z0-9_-]{6,20})[^\s]*/i;
const YOUTU_BE_RE = /https?:\/\/(?:www\.)?youtu\.be\/([A-Za-z0-9_-]{6,20})[^\s]*/i;
const TIKTOK_FULL_RE =
	/https?:\/\/(?:www\.|m\.)?tiktok\.com\/(?:@[\w.-]+\/(?:video|photo)\/|v\/)(\d+)[^\s]*/i;
const TIKTOK_SHORT_RE = /https?:\/\/(?:vm|vt)\.tiktok\.com\/([A-Za-z0-9_-]+)\/?[^\s]*/i;
const X_STATUS_RE =
	/https?:\/\/(?:www\.|mobile\.)?(?:x\.com|twitter\.com)\/([A-Za-z0-9_]{1,30})\/status\/(\d+)[^\s]*/i;
const LINKEDIN_RE =
	/https?:\/\/(?:www\.|m\.)?linkedin\.com\/(?:posts\/([^\s/?#]+)|feed\/update\/(urn:li:[^\s/?#]+))[^\s]*/i;
const GENERIC_HTTP_RE = /https?:\/\/[^\s<>"{}|\\^`[\]]+/i;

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
	tags: string;
	created_at: string;
	updated_at: string;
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

function jsonResponse(data: unknown, status = 200): Response {
	return Response.json(data, {
		status,
		headers: {
			"Cache-Control": "no-store",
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

	const ig = INSTAGRAM_RE.exec(trimmed);
	if (ig) {
		const matched = ig[0];
		const code = ig[1];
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
		return {
			canonicalUrl: `https://www.youtube.com/shorts/${ytShort[1]}`,
			platform: "youtube",
			mediaId: ytShort[1],
			remainingText: trimmed.replace(ytShort[0], "").trim(),
		};
	}

	const ytWatch = YOUTUBE_WATCH_RE.exec(trimmed);
	if (ytWatch) {
		return {
			canonicalUrl: `https://www.youtube.com/watch?v=${ytWatch[1]}`,
			platform: "youtube",
			mediaId: ytWatch[1],
			remainingText: trimmed.replace(ytWatch[0], "").trim(),
		};
	}

	const ytShortLink = YOUTU_BE_RE.exec(trimmed);
	if (ytShortLink) {
		return {
			canonicalUrl: `https://www.youtube.com/watch?v=${ytShortLink[1]}`,
			platform: "youtube",
			mediaId: ytShortLink[1],
			remainingText: trimmed.replace(ytShortLink[0], "").trim(),
		};
	}

	const ttFull = TIKTOK_FULL_RE.exec(trimmed);
	if (ttFull) {
		const clean = ttFull[0].split("?")[0];
		return {
			canonicalUrl: clean,
			platform: "tiktok",
			mediaId: ttFull[1],
			remainingText: trimmed.replace(ttFull[0], "").trim(),
		};
	}

	const ttShort = TIKTOK_SHORT_RE.exec(trimmed);
	if (ttShort) {
		const clean = ttShort[0].split("?")[0];
		return {
			canonicalUrl: clean,
			platform: "tiktok",
			mediaId: ttShort[1],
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
		const clean = liMatch[0].split("?")[0];
		return {
			canonicalUrl: clean,
			platform: "linkedin",
			mediaId: liMatch[1] ?? liMatch[2] ?? null,
			remainingText: trimmed.replace(liMatch[0], "").trim(),
		};
	}

	const generic = GENERIC_HTTP_RE.exec(trimmed);
	if (generic) {
		return {
			canonicalUrl: generic[0],
			platform: "other",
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

async function ensureSchema(db: D1Database): Promise<void> {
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
				tags TEXT NOT NULL DEFAULT '',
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
}

async function parseIngestPayload(request: Request, requestUrl: URL): Promise<ParsedIngestPayload> {
	const queryUrl = requestUrl.searchParams.get("url") ?? "";
	const queryNote = requestUrl.searchParams.get("note") ?? "";
	const querySource = requestUrl.searchParams.get("source") ?? "";
	const queryAgent =
		requestUrl.searchParams.get("agent") ?? requestUrl.searchParams.get("target_agent") ?? "";
	const queryIntent = requestUrl.searchParams.get("intent") ?? "";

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
		};
	}

	return {
		rawUrlText: bodyText.trim() || queryUrl,
		note: queryNote,
		source: querySource || "phone",
		targetAgent: normalizeAgent(queryAgent),
		intent: normalizeIntent(queryIntent),
	};
}

async function handleCreateInbox(request: Request, requestUrl: URL): Promise<Response> {
	const payload = await parseIngestPayload(request, requestUrl);
	const parsedLink = extractMediaLink(payload.rawUrlText);
	if (!parsedLink) {
		return jsonResponse(
			{
				error: "Valid video or post URL not found in request",
				supported_platforms: ["instagram", "youtube", "tiktok", "x", "linkedin"],
			},
			400,
		);
	}

	const note = (payload.note || parsedLink.remainingText).slice(0, 2000).trim();
	const source = (payload.source || "phone").slice(0, 64).trim();
	const now = new Date().toISOString();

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
			await env.DB.prepare(
				"UPDATE inbox_items SET note = ?, intent = ?, source = ?, updated_at = ? WHERE id = ?",
			)
				.bind(updatedNote, payload.intent, source, now, existing.id)
				.run();
			const updated = await env.DB.prepare("SELECT * FROM inbox_items WHERE id = ?")
				.bind(existing.id)
				.first<InboxRow>();
			return jsonResponse({ ok: true, deduplicated: true, item: updated }, 200);
		}
	}

	const id = crypto.randomUUID();
	await env.DB.prepare(
		`INSERT INTO inbox_items (
			id, url, platform, media_id, target_agent, intent, note, source, status, created_at, updated_at
		) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'unread', ?, ?)`,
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
			now,
			now,
		)
		.run();

	const created = await env.DB.prepare("SELECT * FROM inbox_items WHERE id = ?")
		.bind(id)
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
}

async function handleListInbox(requestUrl: URL): Promise<Response> {
	const statusParam = (requestUrl.searchParams.get("status") ?? "").trim().toLowerCase();
	const agentParam = (requestUrl.searchParams.get("agent") ?? "").trim().toLowerCase();
	const agentExact = requestUrl.searchParams.get("agent_exact") === "true";
	const platformParam = (requestUrl.searchParams.get("platform") ?? "").trim().toLowerCase();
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

	const whereClause = clauses.length > 0 ? `WHERE ${clauses.join(" AND ")}` : "";
	params.push(limit);

	const result = await env.DB.prepare(
		`SELECT * FROM inbox_items ${whereClause} ORDER BY created_at DESC LIMIT ?`,
	)
		.bind(...params)
		.all<InboxRow>();

	return jsonResponse({
		count: result.results.length,
		items: result.results,
	});
}

async function handleGetInboxItem(id: string): Promise<Response> {
	const item = await env.DB.prepare("SELECT * FROM inbox_items WHERE id = ?")
		.bind(id)
		.first<InboxRow>();
	if (!item) {
		return jsonResponse({ error: "Inbox item not found" }, 404);
	}
	return jsonResponse({ item });
}

async function handleUpdateInboxItem(id: string, request: Request): Promise<Response> {
	const existing = await env.DB.prepare("SELECT * FROM inbox_items WHERE id = ?")
		.bind(id)
		.first<InboxRow>();
	if (!existing) {
		return jsonResponse({ error: "Inbox item not found" }, 404);
	}

	const bodyText = await readBoundedText(request);
	const parsed = bodyText.trim() ? parseJsonObject(bodyText) : {};

	const statusInput = getStringField(parsed, "status");
	const nextStatus = statusInput !== undefined ? statusInput.trim().toLowerCase() : existing.status;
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
	const nextTags = (getStringField(parsed, "tags") ?? existing.tags).slice(0, 500);
	const now = new Date().toISOString();

	await env.DB.prepare(
		`UPDATE inbox_items
		 SET status = ?, target_agent = ?, intent = ?, note = ?, uploader = ?, caption = ?, summary = ?, tags = ?, updated_at = ?
		 WHERE id = ?`,
	)
		.bind(
			nextStatus,
			nextAgent,
			nextIntent,
			nextNote,
			nextUploader,
			nextCaption,
			nextSummary,
			nextTags,
			now,
			id,
		)
		.run();

	const updated = await env.DB.prepare("SELECT * FROM inbox_items WHERE id = ?")
		.bind(id)
		.first<InboxRow>();

	return jsonResponse({ ok: true, item: updated });
}

async function handleDeleteInboxItem(id: string): Promise<Response> {
	const res = await env.DB.prepare("DELETE FROM inbox_items WHERE id = ?").bind(id).run();
	const deleted = (res.meta.changes ?? 0) > 0;
	if (!deleted) {
		return jsonResponse({ deleted: false, error: "Inbox item not found" }, 404);
	}
	return jsonResponse({ deleted: true, id });
}

function renderDashboardHtml(): Response {
	const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>send-to-agent Inbox</title>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: #0d1117; color: #e6edf3; }
  .wrap { max-width: 880px; margin: 0 auto; padding: 24px 16px 64px; }
  h1 { margin: 0 0 6px; font-size: 24px; }
  .sub { color: #8b949e; margin: 0 0 20px; font-size: 14px; }
  .card { background: #161b22; border: 1px solid #30363d; border-radius: 12px; padding: 16px; margin-bottom: 16px; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; }
  input, select, button { font: inherit; border-radius: 8px; border: 1px solid #30363d; padding: 8px 12px; background: #0d1117; color: #e6edf3; }
  input { flex: 1; min-width: 180px; }
  button { background: #10b981; border-color: #10b981; color: #052e16; font-weight: 600; cursor: pointer; }
  button.sec { background: #21262d; border-color: #30363d; color: #e6edf3; }
  button.del { background: transparent; border-color: #f85149; color: #f85149; padding: 4px 10px; font-size: 12px; }
  .item { border-top: 1px solid #21262d; padding: 12px 0; }
  .item:first-child { border-top: none; }
  .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; margin-right: 6px; background: #21262d; color: #79c0ff; }
  .pill.agent { color: #34d399; }
  .pill.status { color: #fbbf24; }
  a { color: #58a6ff; text-decoration: none; word-break: break-all; }
  .meta { font-size: 13px; color: #8b949e; margin-top: 6px; }
  .summary { margin-top: 8px; font-size: 14px; line-height: 1.5; color: #c9d1d9; white-space: pre-wrap; }
</style>
</head>
<body>
<div class="wrap">
  <h1>send-to-agent Inbox</h1>
  <p class="sub">Your personal multi-platform, multi-agent cloud inbox (Cloudflare Workers + D1).</p>

  <div class="card">
    <div class="row">
      <input id="token" type="password" placeholder="Paste your INGEST_TOKEN (stored only in this browser tab)">
      <button onclick="saveToken()">Connect</button>
    </div>
  </div>

  <div id="app" style="display:none">
    <div class="card">
      <div class="row" style="margin-bottom:8px">
        <input id="newUrl" placeholder="Paste Instagram / YouTube / TikTok / X / LinkedIn URL...">
        <select id="newAgent">
          <option value="all">Agent: All</option>
          <option value="antigravity">Antigravity</option>
          <option value="codex">Codex</option>
          <option value="claude">Claude Code</option>
          <option value="cursor">Cursor</option>
        </select>
        <select id="newIntent">
          <option value="apply">Apply to Project</option>
          <option value="learn">Learn &amp; Archive</option>
          <option value="skill">Turn into Skill</option>
          <option value="idea">Idea</option>
        </select>
      </div>
      <div class="row">
        <input id="newNote" placeholder="Optional note (e.g. 'Try this workflow in our backend')">
        <button onclick="addItem()">Send to Agent</button>
      </div>
    </div>

    <div class="card">
      <div class="row" style="margin-bottom:12px">
        <select id="filterStatus" onchange="loadItems()">
          <option value="all">Status: All</option>
          <option value="unread">Unread</option>
          <option value="downloaded">Downloaded</option>
          <option value="processed">Processed</option>
          <option value="archived">Archived</option>
        </select>
        <select id="filterAgent" onchange="loadItems()">
          <option value="all">Agent: All</option>
          <option value="antigravity">Antigravity</option>
          <option value="codex">Codex</option>
          <option value="claude">Claude Code</option>
          <option value="cursor">Cursor</option>
        </select>
        <button class="sec" onclick="loadItems()">Refresh</button>
      </div>
      <div id="list">Loading...</div>
    </div>
  </div>
</div>
<script>
const tokenInput = document.getElementById('token');
const appEl = document.getElementById('app');
const listEl = document.getElementById('list');
function getToken(){ return sessionStorage.getItem('s2a_token') || ''; }
function saveToken(){
  const v = tokenInput.value.trim();
  if(!v) return;
  sessionStorage.setItem('s2a_token', v);
  appEl.style.display = 'block';
  loadItems();
}
async function api(path, opts={}){
  const res = await fetch(path, { ...opts, headers: { 'Authorization': 'Bearer ' + getToken(), 'Content-Type': 'application/json', ...(opts.headers||{}) } });
  if(res.status === 401){ alert('Unauthorized: check your INGEST_TOKEN'); throw new Error('401'); }
  return res.json();
}
function esc(s){ const d = document.createElement('div'); d.textContent = s || ''; return d.innerHTML; }
async function loadItems(){
  const st = document.getElementById('filterStatus').value;
  const ag = document.getElementById('filterAgent').value;
  const data = await api('/inbox?status=' + encodeURIComponent(st) + '&agent=' + encodeURIComponent(ag) + '&limit=50');
  if(!data.items || data.items.length === 0){ listEl.innerHTML = '<p class="meta">No items yet.</p>'; return; }
  listEl.innerHTML = data.items.map(it =>
    '<div class="item">' +
      '<div class="row" style="justify-content:space-between;align-items:center">' +
        '<div><span class="pill">' + esc(it.platform) + '</span><span class="pill agent">@' + esc(it.target_agent) + '</span><span class="pill status">' + esc(it.status) + '</span></div>' +
        '<button class="del" onclick="delItem(\\'' + esc(it.id) + '\\')">Delete</button>' +
      '</div>' +
      '<div style="margin-top:6px"><a href="' + esc(it.url) + '" target="_blank" rel="noopener">' + esc(it.url) + '</a></div>' +
      (it.note ? '<div class="meta">Note: ' + esc(it.note) + '</div>' : '') +
      (it.summary ? '<div class="summary">' + esc(it.summary) + '</div>' : '') +
      '<div class="meta">' + esc(it.created_at) + ' • intent: ' + esc(it.intent) + (it.tags ? ' • tags: ' + esc(it.tags) : '') + '</div>' +
    '</div>'
  ).join('');
}
async function addItem(){
  const url = document.getElementById('newUrl').value.trim();
  if(!url) return;
  await api('/inbox', { method: 'POST', body: JSON.stringify({
    url,
    target_agent: document.getElementById('newAgent').value,
    intent: document.getElementById('newIntent').value,
    note: document.getElementById('newNote').value.trim(),
    source: 'web-dashboard'
  })});
  document.getElementById('newUrl').value = '';
  document.getElementById('newNote').value = '';
  loadItems();
}
async function delItem(id){ await api('/inbox/' + encodeURIComponent(id), { method: 'DELETE' }); loadItems(); }
if(getToken()){ tokenInput.value = getToken(); appEl.style.display = 'block'; loadItems(); }
</script>
</body>
</html>`;
	return new Response(html, {
		status: 200,
		headers: {
			"Content-Type": "text/html; charset=utf-8",
			"Cache-Control": "no-store",
		},
	});
}

export default {
	async fetch(request: Request): Promise<Response> {
		const url = new URL(request.url);
		try {
			if (request.method === "GET" && url.pathname === "/") {
				return renderDashboardHtml();
			}

			if (request.method === "GET" && url.pathname === "/health") {
				return jsonResponse({
					ok: true,
					service: "send-to-agent-inbox",
					supported_platforms: ["instagram", "youtube", "tiktok", "x", "linkedin"],
					timestamp: new Date().toISOString(),
				});
			}

			const authorized = await verifyBearerToken(request, env.INGEST_TOKEN);
			if (!authorized) {
				return jsonResponse({ error: "Unauthorized" }, 401);
			}

			await ensureSchema(env.DB);

			if (url.pathname === "/inbox" || url.pathname === "/inbox/") {
				if (request.method === "POST") {
					return await handleCreateInbox(request, url);
				}
				if (request.method === "GET") {
					return await handleListInbox(url);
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
