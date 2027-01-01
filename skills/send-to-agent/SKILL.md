---
name: send-to-agent
description: >-
  Pull videos sent from the user's phone (Instagram Reels/Share, YouTube Shorts/Live,
  TikTok, X, LinkedIn, Threads, Reddit) via their personal Cloudflare Workers inbox,
  inspect content (native video OR $0 instant platform subtitles + local Whisper + ffmpeg
  keyframes), proactively match shared video skills/features to the active project while
  developing, show all videos & key highlights in one unified view, and archive searchable
  knowledge.
---

# send-to-agent Skill

Use this skill whenever the user wants to:
- Check, analyze, or apply videos they sent from their phone ("son attığım videoyu incele", "check my inbox", "apply the Reel tactic to our project"),
- View **all shared videos and their key highlights in one place** ("attığım tüm videoları özetle", "tüm videoları tek seferde göster"),
- Proactively discover skills, libraries, or features from their shared videos that match the project they are currently developing,
- Ingest a direct social video URL (Instagram, YouTube, TikTok, X, LinkedIn, Threads, Reddit),
- Search previously learned video tactics (`search_knowledge`), manage local media disk usage (`cleanup_media_files`), or export Markdown (`export_knowledge_markdown`),
- Install and configure `send-to-agent` for the first time on their computer and phone.

---

## Workflow A: Analyze a Video & Apply Its Tactic to the Current Project

Follow these steps in order:

1. **Fetch the incoming video:**
   - **Fast 1-step pull:** call `ingest_next_unread(count=1)` (or `list_inbox(status="unread")` + `ingest_inbox_item(inbox_id=...)` if the user named a specific video).
   - If the user pasted a URL directly in chat: call `fetch_media(url=..., note=...)`.
   - Note: Existing platform subtitles (YouTube/TikTok captions) are automatically extracted at `$0` in ~0.1s, and already-downloaded local videos are reused from disk cache.

2. **Understand the video (choose based on your agent's capabilities):**
   - **If your runtime can inspect `.mp4` videos natively (e.g. Antigravity / Gemini):**
     - Read `item.video_path` directly with your video/file inspection tool (frames + audio) alongside any pre-extracted `item.transcript`.
   - **If your runtime can only read text and images (e.g. Codex, Claude Code, Cursor):**
     - Pass `extract_keyframes=True, transcribe_audio=True` to `ingest_next_unread` / `ingest_inbox_item` / `fetch_media` (or call `extract_media_context(item_id=...)`).
     - Read `transcript` (platform subtitles first, or free local `faster-whisper` fallback) AND inspect the `.jpg` `keyframes` (local `ffmpeg`) to see code, commands, diagrams, or UI shown on screen.

3. **Connect the video's tactic to the user's active project (Core Value!):**
   - When the user is inside a project workspace (or `intent == "apply"` / `"skill"`), inspect the current repository structure (`README`, `package.json`, `pyproject.toml`, relevant source files).
   - Deliver a crisp, actionable report in the user's language covering:
     1. **What the video teaches** (core idea, tools, commands, or workflow shown).
     2. **How it applies to THIS project** (exact files, modules, stack fit, trade-offs, and what to skip if irrelevant).
     3. **Concrete implementation plan** (step-by-step changes or a ready-to-apply skill/rule). Ask if they want you to implement it now.

4. **Archive the knowledge:**
   - Call `save_item_analysis(item_id=item.id, summary=..., tags=..., key_points=..., project_applicability=...)`.
   - This saves the structured analysis in local SQLite FTS5 AND syncs `summary`, `key_points`, `project_applicability`, and `tags` to the user's personal Cloudflare D1 inbox so they appear in the Web Dashboard.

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

---

## Workflow C: Proactive Auto-Matching While Developing a Project (No Extra Prompt Needed!)

When `send-to-agent` is connected to the user's active coding project (e.g. inside Antigravity, Codex, Claude Code, or Cursor):

1. **Check project matches automatically (once per session or when planning a feature):**
   - Call `check_project_matches(project_dir=<active_workspace>, include_unread_inbox=True, limit=3)`.
   - This fingerprints the project's tech stack (`package.json`, `pyproject.toml`, `cloudflare.config.ts`, `skills/`, etc.) and compares it against both saved analyses and any newly arrived unread videos from the user's phone.
2. **Inspect newly shared unread videos if relevant:**
   - If `unread_inbox_count > 0` (the user recently shared a video from their phone), ingest and analyze the latest unread item(s) (`ingest_next_unread`), save structured notes via `save_item_analysis`, and re-check whether the video introduces a skill, library, or optimization suited to the current project.
3. **Proactively offer the best match without spamming:**
   - If a high-relevance match is found, present a short, non-intrusive offer at the end of your reply (or before starting a related task) using the user's language, for example:
     - **TR:** *"Gönderdiğiniz videoda (`<başlık/link>`) tam bu projeye uygun bir skill/özellik buldum (`<1 cümle özet>`). Bunu kurup projede kullanmamı ister misiniz?"*
     - **EN:** *"I found a skill/feature in your shared video (`<title/link>`) that fits this project (`<1-line summary>`). Would you like me to install and apply it?"*
4. **Install in 1 click & prevent repeat suggestions:**
   - If the user accepts a skill recommendation, call `generate_skill_from_video(item_id=..., project_dir=<workspace>, target_format="agents" | "claude" | "cursor")` to write a ready-to-use `SKILL.md` / `.mdc` rule directly into the project (this also marks it applied automatically).
   - If the user applies a feature manually or declines, call `mark_applied_to_project(item_id=..., project_name=..., decision="applied" | "skipped", note=...)` so the same video is not suggested again for this project.

---

## Workflow D: Single-View Overview of All Videos, Repos & Articles

Whenever the user asks to see all their shared videos, GitHub repos, or articles and key takeaways together ("attığım tüm videoları tek seferde göster", "tüm videoların önemli kısımlarını özetle", "show all my videos"):

1. Call `get_video_overview(include_cloud=True, limit=50, output_format="markdown")` (or `"json"` if filtering by `starred_only`, `collection`, or `platform`).
2. Present a clean, scannable digest grouping each item with its **platform** (Instagram, YouTube, TikTok, X, LinkedIn, Threads, Reddit, GitHub, Article), **status**, **short summary**, **key bullet highlights**, **mined repos/packages/commands**, and **project applicability**.
3. Offer optional follow-ups: starring (`toggle_saved_star`), grouping into a collection (`set_saved_collection`), exporting Markdown (`export_knowledge_markdown`), checking disk usage (`get_knowledge_stats`), freeing old `.mp4` files while keeping notes (`cleanup_media_files(dry_run=True)`), or running `send-to-agent sync --watch` for zero-wait background prefetching.
