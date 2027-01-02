import { exports } from "cloudflare:workers";
import { describe, expect, it } from "vite-plus/test";

const AUTH_HEADER = { Authorization: "Bearer test-secret-token" };

interface InboxItem {
	id: string;
	url: string;
	platform: string;
	media_id: string | null;
	target_agent: string;
	intent: string;
	note: string;
	source: string;
	status: string;
	summary: string;
	tags: string;
}

describe("send-to-agent-inbox worker", () => {
	it("serves PWA manifest, service worker, icons, share target, and health without auth", async () => {
		const dashRes = await exports.default.fetch("https://example.com/");
		expect(dashRes.status).toBe(200);
		expect(dashRes.headers.get("Content-Type")).toContain("text/html");
		const dashHtml = await dashRes.text();
		expect(dashHtml).toContain("send-to-agent");
		expect(dashHtml).toContain("/manifest.webmanifest");

		const shareRes = await exports.default.fetch(
			"https://example.com/share?url=https://www.instagram.com/reel/Abc123/",
		);
		expect(shareRes.status).toBe(200);
		expect(shareRes.headers.get("Content-Type")).toContain("text/html");
		expect(await shareRes.text()).toContain("Ajanına Yolla");

		const manifestRes = await exports.default.fetch("https://example.com/manifest.webmanifest");
		expect(manifestRes.status).toBe(200);
		expect(manifestRes.headers.get("Content-Type")).toContain("application/manifest+json");
		const manifest = await manifestRes.json<{
			short_name: string;
			share_target: { action: string; method: string };
			icons: Array<{ src: string; sizes: string }>;
		}>();
		expect(manifest.short_name).toBe("Ajanına Yolla");
		expect(manifest.share_target.action).toBe("/share");
		expect(manifest.share_target.method).toBe("GET");
		expect(manifest.icons.length).toBeGreaterThanOrEqual(2);

		const swRes = await exports.default.fetch("https://example.com/sw.js");
		expect(swRes.status).toBe(200);
		expect(swRes.headers.get("Content-Type")).toContain("application/javascript");
		expect(await swRes.text()).toContain("fetch");

		const icon192 = await exports.default.fetch("https://example.com/icon-192.png");
		expect(icon192.status).toBe(200);
		expect(icon192.headers.get("Content-Type")).toBe("image/png");
		const pngBytes = new Uint8Array(await icon192.arrayBuffer());
		// PNG magic header: 0x89 0x50 0x4E 0x47
		expect(pngBytes[0]).toBe(0x89);
		expect(pngBytes[1]).toBe(0x50);
		expect(pngBytes[2]).toBe(0x4e);
		expect(pngBytes[3]).toBe(0x47);

		const icon512 = await exports.default.fetch("https://example.com/icon-512.png");
		expect(icon512.status).toBe(200);
		expect(icon512.headers.get("Content-Type")).toBe("image/png");

		const healthRes = await exports.default.fetch("https://example.com/health");
		expect(healthRes.status).toBe(200);
		const body = await healthRes.json<{
			ok: boolean;
			service: string;
			pwa_share_target: boolean;
		}>();
		expect(body.ok).toBe(true);
		expect(body.service).toBe("send-to-agent-inbox");
		expect(body.pwa_share_target).toBe(true);
	});

	it("rejects unauthorized requests", async () => {
		const res = await exports.default.fetch("https://example.com/inbox");
		expect(res.status).toBe(401);
	});

	it("supports multi-platform links and per-agent channel routing", async () => {
		// 1. Instagram Reel targeted to codex
		const igRes = await exports.default.fetch(
			"https://example.com/inbox?agent=codex&intent=apply&source=android",
			{
				method: "POST",
				headers: { ...AUTH_HEADER, "Content-Type": "text/plain" },
				body: "Harika prompt tekniği https://www.instagram.com/reel/IgCode123/?igsh=abc",
			},
		);
		expect(igRes.status).toBe(201);
		const ig = await igRes.json<{ item: InboxItem }>();
		expect(ig.item.platform).toBe("instagram");
		expect(ig.item.target_agent).toBe("codex");
		expect(ig.item.note).toBe("Harika prompt tekniği");

		// 2. YouTube Short targeted to antigravity
		const ytRes = await exports.default.fetch("https://example.com/inbox", {
			method: "POST",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				url: "https://youtube.com/shorts/AbCdEf12345?feature=share",
				target_agent: "antigravity",
				intent: "skill",
			}),
		});
		expect(ytRes.status).toBe(201);
		const yt = await ytRes.json<{ item: InboxItem }>();
		expect(yt.item.platform).toBe("youtube");
		expect(yt.item.media_id).toBe("AbCdEf12345");
		expect(yt.item.target_agent).toBe("antigravity");

		// 3. TikTok targeted to all agents
		const ttRes = await exports.default.fetch("https://example.com/inbox", {
			method: "POST",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				url: "https://www.tiktok.com/@builder/video/7400011223344?is_from_webapp=1",
				target_agent: "all",
			}),
		});
		expect(ttRes.status).toBe(201);
		const tt = await ttRes.json<{ item: InboxItem }>();
		expect(tt.item.platform).toBe("tiktok");
		expect(tt.item.media_id).toBe("7400011223344");

		// 4. X (Twitter) post
		const xRes = await exports.default.fetch("https://example.com/inbox", {
			method: "POST",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				url: "https://x.com/ai_builder/status/1899999999999999999?s=20",
				target_agent: "claude",
			}),
		});
		expect(xRes.status).toBe(201);
		const xItem = await xRes.json<{ item: InboxItem }>();
		expect(xItem.item.platform).toBe("x");
		expect(xItem.item.url).toBe("https://x.com/ai_builder/status/1899999999999999999");

		// Filter for codex -> gets codex item + 'all' item (2 total), NOT antigravity or claude
		const codexListRes = await exports.default.fetch(
			"https://example.com/inbox?status=unread&agent=codex",
			{ headers: AUTH_HEADER },
		);
		expect(codexListRes.status).toBe(200);
		const codexList = await codexListRes.json<{ count: number; items: Array<InboxItem> }>();
		expect(codexList.count).toBe(2);
		const codexAgents = new Set(codexList.items.map((i) => i.target_agent));
		expect(codexAgents.has("codex")).toBe(true);
		expect(codexAgents.has("all")).toBe(true);
		expect(codexAgents.has("antigravity")).toBe(false);

		// Exact filter for codex -> gets only 1 item
		const exactRes = await exports.default.fetch(
			"https://example.com/inbox?status=unread&agent=codex&agent_exact=true",
			{ headers: AUTH_HEADER },
		);
		const exactList = await exactRes.json<{ count: number; items: Array<InboxItem> }>();
		expect(exactList.count).toBe(1);
		expect(exactList.items[0].id).toBe(ig.item.id);
	});

	it("deduplicates unread items per agent and supports PATCH & DELETE", async () => {
		const firstRes = await exports.default.fetch("https://example.com/inbox", {
			method: "POST",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				url: "https://www.instagram.com/reel/Dedup999/",
				target_agent: "codex",
				note: "v1",
			}),
		});
		expect(firstRes.status).toBe(201);
		const first = await firstRes.json<{ item: InboxItem }>();

		const dupRes = await exports.default.fetch("https://example.com/inbox", {
			method: "POST",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				url: "https://instagram.com/reels/Dedup999/",
				target_agent: "codex",
				note: "v2",
			}),
		});
		expect(dupRes.status).toBe(200);
		const dup = await dupRes.json<{ deduplicated: boolean; item: InboxItem }>();
		expect(dup.deduplicated).toBe(true);
		expect(dup.item.id).toBe(first.item.id);
		expect(dup.item.note).toBe("v2");

		const patchRes = await exports.default.fetch(`https://example.com/inbox/${first.item.id}`, {
			method: "PATCH",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				status: "processed",
				summary: "Applied to project",
				key_points: "- Point A\n- Point B",
				project_applicability: "Useful in worker/src/index.ts",
				tags: "ai, workflow",
			}),
		});
		expect(patchRes.status).toBe(200);
		const patched = await patchRes.json<{
			item: InboxItem & { key_points: string; project_applicability: string };
		}>();
		expect(patched.item.status).toBe("processed");
		expect(patched.item.key_points).toContain("Point A");
		expect(patched.item.project_applicability).toContain("worker/src/index.ts");

		const delRes = await exports.default.fetch(`https://example.com/inbox/${first.item.id}`, {
			method: "DELETE",
			headers: AUTH_HEADER,
		});
		expect(delRes.status).toBe(200);
	});

	it("supports expanded platforms, /inbox/stats, search (?q=), and hardened CSP headers", async () => {
		const dashRes = await exports.default.fetch("https://example.com/");
		expect(dashRes.headers.get("Content-Security-Policy")).toContain("script-src 'nonce-");
		expect(dashRes.headers.get("X-Frame-Options")).toBe("DENY");
		expect(dashRes.headers.get("X-Content-Type-Options")).toBe("nosniff");
		const dashHtml = await dashRes.text();
		expect(dashHtml).toContain("digestBtn");
		expect(dashHtml).toContain("searchInput");

		const sharePayload = [
			{
				url: "https://www.instagram.com/share/reel/Share999/?igsh=abc.",
				expectedPlatform: "instagram",
				expectedId: "Share999",
				agent: "antigravity",
				note: "Instagram share reel trick",
			},
			{
				url: "https://www.threads.com/@ai_dev/post/ThCode123?xmt=1",
				expectedPlatform: "threads",
				expectedId: "ThCode123",
				agent: "codex",
				note: "Threads prompt pattern",
			},
			{
				url: "https://www.reddit.com/r/LocalLLaMA/comments/1abc999/whisper_speed/?utm_source=share",
				expectedPlatform: "reddit",
				expectedId: "1abc999",
				agent: "claude",
				note: "Whisper optimization thread",
			},
			{
				url: "https://www.youtube.com/live/LiveVid9999",
				expectedPlatform: "youtube",
				expectedId: "LiveVid9999",
				agent: "all",
				note: "Cloudflare D1 live demo",
			},
		];

		const beforeStatsRes = await exports.default.fetch("https://example.com/inbox/stats", {
			headers: AUTH_HEADER,
		});
		expect(beforeStatsRes.status).toBe(200);
		const beforeStats = await beforeStatsRes.json<{ total: number; unread: number }>();

		for (const entry of sharePayload) {
			const res = await exports.default.fetch("https://example.com/inbox", {
				method: "POST",
				headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
				body: JSON.stringify({
					url: entry.url,
					target_agent: entry.agent,
					note: entry.note,
				}),
			});
			expect(res.status).toBe(201);
			const body = await res.json<{ item: InboxItem }>();
			expect(body.item.platform).toBe(entry.expectedPlatform);
			expect(body.item.media_id).toBe(entry.expectedId);
		}

		// Stats endpoint returns exact deltas
		const statsRes = await exports.default.fetch("https://example.com/inbox/stats", {
			headers: AUTH_HEADER,
		});
		expect(statsRes.status).toBe(200);
		const stats = await statsRes.json<{
			total: number;
			unread: number;
			by_platform: Record<string, number>;
		}>();
		expect(stats.total).toBe(beforeStats.total + 4);
		expect(stats.unread).toBe(beforeStats.unread + 4);
		expect(stats.by_platform.threads).toBe(1);
		expect(stats.by_platform.reddit).toBe(1);

		// Search endpoint (?q=) matches notes/tags/summaries
		const searchRes = await exports.default.fetch("https://example.com/inbox?q=whisper", {
			headers: AUTH_HEADER,
		});
		expect(searchRes.status).toBe(200);
		const searchBody = await searchRes.json<{ count: number; items: Array<InboxItem> }>();
		expect(searchBody.count).toBe(1);
		expect(searchBody.items[0].platform).toBe("reddit");
	});

	it("supports GitHub repos, web articles, stars, collections, extracted_resources, and /share chips", async () => {
		const shareRes = await exports.default.fetch(
			"https://example.com/share?url=https://github.com/modelcontextprotocol/python-sdk",
		);
		expect(shareRes.status).toBe(200);
		expect(shareRes.headers.get("Content-Security-Policy")).toContain("script-src 'nonce-");
		const shareHtml = await shareRes.text();
		expect(shareHtml).toContain("quickChips");
		expect(shareHtml).toContain("collectionInput");

		const ghRes = await exports.default.fetch("https://example.com/inbox", {
			method: "POST",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				url: "https://github.com/modelcontextprotocol/python-sdk?tab=readme-ov-file",
				target_agent: "antigravity",
				intent: "skill",
				collection: "ai-skills",
				starred: true,
				note: "Skill olarak kur",
			}),
		});
		expect(ghRes.status).toBe(201);
		const gh = await ghRes.json<{
			item: InboxItem & { starred: number; collection: string };
		}>();
		expect(gh.item.platform).toBe("github");
		expect(gh.item.media_id).toBe("modelcontextprotocol_python-sdk");
		expect(gh.item.starred).toBe(1);
		expect(gh.item.collection).toBe("ai-skills");

		const artRes = await exports.default.fetch("https://example.com/inbox", {
			method: "POST",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				url: "https://developers.cloudflare.com/d1/best-practices/",
				target_agent: "codex",
				collection: "backend",
				note: "D1 best practices",
			}),
		});
		expect(artRes.status).toBe(201);
		const art = await artRes.json<{
			item: InboxItem & { starred: number; collection: string };
		}>();
		expect(art.item.platform).toBe("article");
		expect(art.item.collection).toBe("backend");
		expect(art.item.starred).toBe(0);

		const patchRes = await exports.default.fetch(`https://example.com/inbox/${art.item.id}`, {
			method: "PATCH",
			headers: { ...AUTH_HEADER, "Content-Type": "application/json" },
			body: JSON.stringify({
				starred: true,
				collection: "ai-skills",
				extracted_resources: {
					repos: ["https://github.com/modelcontextprotocol/python-sdk"],
					packages: ["httpx"],
					commands: ["uv add httpx"],
				},
			}),
		});
		expect(patchRes.status).toBe(200);
		const patched = await patchRes.json<{
			item: InboxItem & {
				starred: number;
				collection: string;
				extracted_resources: string;
			};
		}>();
		expect(patched.item.starred).toBe(1);
		expect(patched.item.collection).toBe("ai-skills");
		expect(JSON.parse(patched.item.extracted_resources)).toMatchObject({
			repos: ["https://github.com/modelcontextprotocol/python-sdk"],
			packages: ["httpx"],
		});

		const filteredRes = await exports.default.fetch(
			"https://example.com/inbox?starred=true&collection=ai-skills",
			{ headers: AUTH_HEADER },
		);
		expect(filteredRes.status).toBe(200);
		const filtered = await filteredRes.json<{ count: number; items: Array<InboxItem> }>();
		expect(filtered.count).toBe(2);

		const statsRes = await exports.default.fetch("https://example.com/inbox/stats", {
			headers: AUTH_HEADER,
		});
		const stats = await statsRes.json<{
			starred: number;
			by_collection: Record<string, number>;
			by_platform: Record<string, number>;
		}>();
		expect(stats.starred).toBeGreaterThanOrEqual(2);
		expect(stats.by_collection["ai-skills"]).toBe(2);
		expect(stats.by_platform.github).toBeGreaterThanOrEqual(1);
		expect(stats.by_platform.article).toBeGreaterThanOrEqual(1);
	});

	it("requires confirm=true before clearing inbox via DELETE /inbox and exposes Clear Inbox button", async () => {
		const dashRes = await exports.default.fetch("https://example.com/");
		const dashHtml = await dashRes.text();
		expect(dashHtml).toContain("clearAllBtn");

		const unconfirmed = await exports.default.fetch("https://example.com/inbox", {
			method: "DELETE",
			headers: AUTH_HEADER,
		});
		expect(unconfirmed.status).toBe(400);

		const clearedRes = await exports.default.fetch("https://example.com/inbox?confirm=true", {
			method: "DELETE",
			headers: AUTH_HEADER,
		});
		expect(clearedRes.status).toBe(200);
		const cleared = await clearedRes.json<{ cleared: boolean; deleted_count: number }>();
		expect(cleared.cleared).toBe(true);
		expect(cleared.deleted_count).toBeGreaterThanOrEqual(1);

		const afterStats = await (
			await exports.default.fetch("https://example.com/inbox/stats", { headers: AUTH_HEADER })
		).json<{ total: number }>();
		expect(afterStats.total).toBe(0);
	});
});
