---
name: send-to-agent
description: >-
  Pull videos sent from the user's phone (Instagram Reels, YouTube Shorts,
  TikTok, X, LinkedIn) via their personal Cloudflare Workers inbox, inspect the
  content (native video OR $0 local Whisper transcript + ffmpeg keyframes),
  research how to apply the tactic directly to the user's active project, and
  archive searchable knowledge. Also guides first-time setup and Android
  shortcut export.
---

# send-to-agent Skill

Use this skill whenever the user wants to:
- Check, analyze, or apply videos they sent from their phone ("son attığım videoyu incele", "check my inbox", "apply the Reel tactic to our project"),
- Ingest a direct social video URL (Instagram, YouTube Shorts, TikTok, X, LinkedIn),
- Search previously learned video tactics (`search_knowledge`),
- Install and configure `send-to-agent` for the first time on their computer and phone.

---

## Workflow A: Analyze a Video & Apply Its Tactic to the Current Project

Follow these steps in order:

1. **Fetch the incoming video:**
   - If the user sent it from their phone: call `list_inbox(status="unread")` (filtered automatically by `SEND_TO_AGENT_DEFAULT_AGENT` if configured; pass `agent="all"` if the user asks for everything).
   - Pick the latest item (or the specific one the user named) and call `ingest_inbox_item(inbox_id=...)`.
   - If the user pasted a URL directly in chat: call `fetch_media(url=..., note=...)`.

2. **Understand the video (choose based on your agent's capabilities):**
   - **If your runtime can inspect `.mp4` videos natively (e.g. Antigravity / Gemini):**
     - Read `item.video_path` directly with your video/file inspection tool (frames + audio).
   - **If your runtime can only read text and images (e.g. Codex, Claude Code, Cursor):**
     - Pass `extract_keyframes=True, transcribe_audio=True` to `ingest_inbox_item` / `fetch_media` (or call `extract_media_context(item_id=...)`).
     - Read the returned `transcript` (generated locally with free `faster-whisper`) AND inspect the returned `.jpg` `keyframes` (generated locally with `ffmpeg`) to see code, commands, diagrams, or UI shown on screen.

3. **Connect the video's tactic to the user's active project (Core Value!):**
   - When the user is inside a project workspace (or `intent == "apply"` / `"skill"`), inspect the current repository structure (`README`, `package.json`, `pyproject.toml`, relevant source files).
   - Deliver a crisp, actionable report in the user's language covering:
     1. **What the video teaches** (core idea, tools, commands, or workflow shown).
     2. **How it applies to THIS project** (exact files, modules, stack fit, trade-offs, and what to skip if irrelevant).
     3. **Concrete implementation plan** (step-by-step changes or a ready-to-apply skill/rule). Ask if they want you to implement it now.

4. **Archive the knowledge:**
   - Call `save_item_analysis(item_id=item.id, summary=..., tags=..., key_points=..., project_applicability=...)`.
   - This saves the knowledge in local SQLite FTS5 AND marks the item `processed` in the user's personal Cloudflare D1 inbox.

---

## Workflow B: First-Time Automated Setup (When User Asks to Install)

If `get_setup_status` fails or the user asks you to install `send-to-agent`:

1. Ensure `mcp-server/` dependencies are installed:
   - Basic (native video agents): `cd mcp-server && uv sync`
   - With free local speech-to-text (for Codex / Claude Code / Cursor): `cd mcp-server && uv sync --extra transcribe`
2. Deploy the user's **own personal Cloudflare Worker** (`worker/` — requires Node.js `^22.19.0 || ^24.11.0 || >=26.0.0`, only needed for 24/7 phone sharing; skip if the user only pastes links in chat):
   - Never touch existing Cloudflare Workers/sites on their account; this deploys an isolated Worker named `send-to-agent-inbox` with its own D1 database `send-to-agent-db`, built-in Android PWA Web Share Target (`/manifest.webmanifest`, `/sw.js`, `/share`), and `traces: false` ($0 free tier).
   - Run `cd worker && npm install && npx cf auth login`, then run `cd ../mcp-server && uv run send-to-agent setup --deploy --lang <tr|en>` (auto-detects the deployed Worker URL from `cf deploy` output).
3. Register `send-to-agent-mcp` in the user's AI agent MCP configuration (setting `SEND_TO_AGENT_DEFAULT_AGENT` to `antigravity`, `codex`, `claude`, or `cursor` if they use multiple agents on the same computer).
4. Hand the user their personal Android PWA setup link (`https://<worker>/#token=<token>` — no Play Store app or JSON transfer needed!) OR the optional `ajanina-yolla-android.json` file + `docs/setup-guide.md` / `docs/setup-guide.tr.md` (iOS uses manual Apple Shortcuts).
5. Remind the user never to commit or share `.env`, the `#token=...` PWA link, or generated `*-android.json` files publicly because they contain their personal `INGEST_TOKEN`.
