<p align="center">
  <img src="./assets/logo.svg" alt="send-to-agent logo" width="128" height="128" />
</p>

<h1 align="center">send-to-agent <small>v1.9</small></h1>

<p align="center">
  <strong>Teach your AI coding agents new tactics straight from your phone — in 1 tap.</strong><br/>
  Share any <strong>Instagram Reel, YouTube Short/Live, TikTok, X, LinkedIn, Threads, Reddit video, GitHub repository, or web article</strong> to your personal free Cloudflare inbox and let <strong>Antigravity, Codex, Claude Code, or Cursor</strong> study it, proactively match it to your active project, and even turn it into a reusable skill.
</p>

<p align="center">
  <strong>Release v1.9 (1.9.0)</strong> •
  <a href="./README.tr.md">🇹🇷 Türkçe Rehber</a> •
  <a href="./docs/setup-guide.md">📱 Mobile & Desktop Setup Guide</a> •
  <a href="./skills/send-to-agent/SKILL.md">🧠 Universal Agent Skill</a> •
  <a href="./LICENSE">MIT License</a>
</p>

<p align="center">
  <a href="https://deploy.workers.cloudflare.com/?url=https://github.com/ahmetsozerii/send-to-agent/tree/main/worker">
    <img src="https://deploy.workers.cloudflare.com/button" alt="Deploy to Cloudflare" />
  </a>
</p>

---

<p align="center">
  <img src="./assets/architecture.svg" alt="send-to-agent architecture" width="100%" />
</p>

## Why `send-to-agent`?

You are scrolling Instagram, YouTube Shorts, TikTok, X, Reddit, or GitHub on your phone and spot an awesome AI workflow, skill, library, or prompt trick you want to use in your codebase. Normally you bookmark it and forget it — or waste 15 minutes re-explaining it to your AI agent.

With **`send-to-agent`**:
1. Tap **Share → Send to Agent** on your phone (optionally pick an agent, add a 1-tap quick-note chip, or group into a collection).
2. Your agent can pull everything in one unified **All Videos & Highlights Overview**, OR **proactively inspect your shared videos while you work on a project** and ask:
   > *"I found a skill in a video you shared that fits this project (`cloudflare`, `mcp`). Want me to install and apply it?"*
3. If you say yes, your agent turns the video straight into a reusable `.agents/skills/<slug>/SKILL.md` (or `.claude/skills/` / `.cursor/rules/`) file with 1 tool call — while archiving every insight, repo, and CLI command in a searchable SQLite FTS5 knowledge base.

---

## Features & \$0 Cost Guarantee

- **9 Supported Content Sources:** Instagram Reels/Posts/Share, YouTube Shorts/Videos/Live, TikTok, X (`x.com` / `fxtwitter` / `vxtwitter`), LinkedIn (`lnkd.in`), Threads, Reddit, **GitHub Repositories** (auto-reads repo metadata + README via GitHub API), and **Web Articles / Blog Posts** (clean HTML reader).
- **Subtitle-First Speed & Local Cache (\$0):** Automatically pulls existing platform subtitles (VTT/SRT) in ~1 second at \$0 before ever touching Whisper, reuses cached `.mp4` files, caps downloads at `720p` by default, and runs `ffmpeg` keyframes + `faster-whisper` in parallel.
- **Unified All-Videos Digest & Proactive Project Matching:**
  - **`get_video_overview` + Dashboard "All Summaries" Panel:** View every shared video/article, status, star, collection, and key highlights in one place.
  - **`check_project_matches`:** Inspects your active workspace (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, skills) and surfaces matching shared videos/repos proactively so you never have to re-prompt.
  - **`generate_skill_from_video`:** One-click conversion of any analyzed video/article into a project-ready `SKILL.md` or Cursor `.mdc` rule, complete with auto-mined GitHub repos, packages, and CLI commands.
- **100% Individual & Private (\$0/month):** Every user deploys to their **own** Cloudflare Free account (100,000 requests/day + D1 5M reads/day + `traces: false`). No central server ever sees your links.
- **Zero-App Android Setup + Terminal QR Onboarding:** Open your personal Worker URL in Android Chrome (or scan the terminal QR code printed by `send-to-agent qr`) → tap **Install App** → **"Ajanına Yolla"** appears directly inside your phone's Share menu with 1-tap quick-note chips, collections, and stars.
- **Hardened Bilingual Web Dashboard:** Built with strict per-request CSP nonces, zero `innerHTML`, live `/inbox/stats`, search (`?q=`), favorites (`★`), collections, mined repo/package pills, and one-click digest copy.
- **Background Pre-Fetch CLI (`send-to-agent sync`):** Pre-download unread phone shares (optionally `--watch`) in the background so videos, transcripts, and keyframes are already waiting locally when you open your IDE.

---

## 60-Second Quickstart

### Option 1: One-Line Bilingual Installer (Recommended)
Asks your language (**Turkish / English**), checks **Git**, **`uv`**, and **Node.js `22.19+` / `24.11+`**, installs dependencies (with optional \$0 local Whisper), installs `SKILL.md`, optionally deploys to **your own** free Cloudflare account (opt-in `[y/N]` or pass `--deploy-cloudflare` / `-DeployCloudflare`), **auto-detects your Worker URL**, prints a **terminal QR code** for instant phone pairing, and outputs your MCP config snippet:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.sh | bash
```

### Option 2: Let Your AI Agent Install It Automatically
Give your AI coding agent (Antigravity, Codex, Claude Code, or Cursor) this prompt:
```text
Clone https://github.com/ahmetsozerii/send-to-agent and follow skills/send-to-agent/SKILL.md (Workflow B) to install the MCP server, deploy the Worker to my Cloudflare account, and print my mobile PWA QR code.
```

### Option 3: Manual CLI Setup & Commands
**Prerequisites:** [Git](https://git-scm.com/), [Python 3.11+](https://www.python.org/) + [uv](https://docs.astral.sh/uv/), [Node.js 22.19+ / 24.11+](https://nodejs.org/) *(only for Cloudflare Worker)*, and optional [ffmpeg](https://ffmpeg.org/) *(for keyframes)*.

```bash
# 1. Clone and install the local Python MCP server
git clone https://github.com/ahmetsozerii/send-to-agent.git
cd send-to-agent/mcp-server

# Basic install (for video-native agents like Antigravity):
uv sync
# OR include $0 local Whisper transcription (recommended for Codex / Claude Code / Cursor):
uv sync --extra transcribe

# 2. Sign in to YOUR Cloudflare account (isolated Worker — never touches existing sites)
cd ../worker
npm ci
npx cf auth login

# 3. Run the interactive wizard (deploys Worker + D1, writes .env, prints QR + MCP configs)
cd ../mcp-server
uv run send-to-agent setup --deploy --lang en

# Useful CLI utilities:
uv run send-to-agent qr                  # Reprint mobile PWA pairing QR code in terminal
uv run send-to-agent sync --watch        # Background pre-fetcher for unread phone shares
uv run send-to-agent export-android      # Export Android HTTP Shortcuts .json file
uv run send-to-agent uninstall           # Cleanly remove skills & local files (add --keep-data to keep DB/videos)
```

---

## Prompts for Every AI Agent

| AI Agent | Example Prompt |
| :--- | :--- |
| **Codex** | `$send-to-agent inspect my latest video and check if any of my shared videos match this project` |
| **Antigravity** | `Show me all my shared videos with their key takeaways, and check if any skill fits our active project` |
| **Claude Code** | `/send-to-agent ingest my unread videos (with transcript + keyframes) and generate a project skill from the best one` |
| **Cursor / Windsurf** | `Use send-to-agent MCP tools to pull my latest inbox item and generate a .cursor/rules/ file from it` |

---

## Multi-Agent Routing on One Computer

Running Antigravity, Codex, and Claude Code on the same PC? Give each agent its own `SEND_TO_AGENT_DEFAULT_AGENT` env var in its MCP config:

```json
{
  "mcpServers": {
    "send-to-agent": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/send-to-agent/mcp-server", "send-to-agent-mcp"],
      "env": {
        "SEND_TO_AGENT_DEFAULT_AGENT": "claude"
      }
    }
  }
}
```

When you share a link on your phone and pick **Claude Code**, only Claude sees it (while shares marked **All Agents** are visible to every agent).

---

## MCP Tools Reference

| Tool | Description |
| :--- | :--- |
| `get_setup_status` | Verifies local DB, disk usage, `yt-dlp`, `ffmpeg`, `faster-whisper`, supported platforms, and Cloudflare Worker health |
| `list_inbox` | Lists cloud inbox items (filterable by `status`, `agent`, `platform`, `q`, `starred_only`, `collection`) |
| `push_to_inbox` | Enqueues a video, GitHub repo, or article URL into your cloud inbox (supports routing, collections, stars) |
| `ingest_inbox_item` / `ingest_next_unread` | Downloads `.mp4` / GitHub README / article text, extracts `$0` subtitles + auto-mined repos/packages/commands, and optionally runs local keyframes + Whisper |
| `fetch_media` | Directly ingests any pasted URL (video, GitHub repo, or web article) without needing Cloudflare configured |
| `extract_media_context` | Runs `$0` local `ffmpeg` keyframes + `faster-whisper` transcription (skipping Whisper when subtitles already exist) |
| `save_item_analysis` | Saves summary, tags, key points, project applicability, and mined resources to SQLite FTS5 + Cloudflare D1 |
| `get_video_overview` | Returns **ALL** shared videos/articles + key highlights in one unified JSON or Markdown view (filterable by `starred_only`, `collection`) |
| `check_project_matches` | Scans the active project's stack and proactively matches saved/unread videos & repos with ready-to-ask TR/EN suggestions |
| `generate_skill_from_video` | Turns an analyzed video/article into a ready-to-use `.agents/skills/<slug>/SKILL.md`, `.claude/skills/`, or `.cursor/rules/<slug>.mdc` file |
| `mark_applied_to_project` | Records a tactic/skill as `applied` or `skipped` for a specific project so it won't be re-suggested |
| `toggle_saved_star` / `set_saved_collection` | Stars/unstars or assigns a collection group locally and syncs to Cloudflare D1 |
| `search_knowledge` / `list_saved_items` | Full-text FTS5 search and filtered listing across all archived items |
| `get_knowledge_stats` | Local & cloud statistics (platforms, agents, top tags, disk storage usage) |
| `cleanup_media_files` / `purge_all_videos` / `delete_saved_item` | Frees old `.mp4`/`.jpg` files, purges **all** downloaded videos/cache (with `dry_run=True` preview, optional SQLite `VACUUM` & cloud clear), or deletes a single item |
| `export_knowledge_markdown` | Exports your saved archive to an Obsidian/Notion-compatible Markdown digest |
| `export_android_shortcut` | Exports a personalized Android HTTP Shortcuts `.json` file |
| `mark_inbox_status` / `delete_inbox_item` | Updates status or permanently deletes an item in the cloud inbox |

---

## Upgrade (Keeps All Your Old Videos & Settings)

Already installed an older version? Upgrade cleanly in 1 command — your existing **`knowledge.db`**, **downloaded videos**, **notes**, and **`.env`** are automatically backed up (`~/.send-to-agent/backups/`) and migrated to the new schema without old version conflicts blocking you:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/upgrade.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/upgrade.sh | bash
```

**Or via local CLI:**
```bash
uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent upgrade
# Add --deploy-cloudflare to also update your personal Cloudflare Worker (D1 data stays intact)
```

---

## Clear All Videos & Reclaim Storage / Memory

Want to wipe downloaded `.mp4`/`.jpg` cache files (or reset your entire local + cloud video list)?

- **Ask your AI agent directly:** *"Clear all my downloaded videos and show how much space will be freed"* (runs `purge_all_videos(dry_run=True)` first, then executes after confirmation).
- **Via CLI:**
  ```bash
  # Preview files & MB to be freed (safe dry-run):
  uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent clean --dry-run

  # Delete ALL downloaded .mp4/.jpg media files (keeps your text summaries & notes):
  uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent clean

  # Delete ALL media files + reset SQLite DB (VACUUM) + clear personal Cloudflare inbox:
  uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent clean --all --cloud
  ```
- **From Web Dashboard:** Click **Clear Inbox** (with confirmation prompt) to empty your personal cloud inbox.

---

## 1-Click Full Uninstall

Remove everything related to `send-to-agent` (all agent `SKILL.md` folders, `"send-to-agent"` entries in detected MCP configs with `.bak` backups, `~/.send-to-agent`, and optionally **only** your isolated `send-to-agent-inbox` Worker + `send-to-agent-db` D1) in 1 command:

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/uninstall.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/uninstall.sh | bash
```

**Or via local CLI:**
```bash
uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent uninstall --dry-run
uv run --directory ~/.send-to-agent/repo/mcp-server send-to-agent uninstall
# Pass --keep-data to keep your SQLite DB & videos, or --delete-cloudflare to also remove send-to-agent-inbox/db
```

> **Cloudflare Safety Guarantee:** Uninstall and upgrade scripts **never** touch any other Cloudflare Worker or site on your account.

---

## Security & Privacy

- All cloud inbox endpoints require `Authorization: Bearer <INGEST_TOKEN>` verified with constant-time SHA-256 `crypto.subtle.timingSafeEqual`.
- Web Dashboard & `/share` PWA enforce per-request CSP nonces, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, and zero `innerHTML`.
- `.env` and exported `*-android.json` files are `.gitignore`d by default — **never commit or share them publicly**.
- Licensed under the [MIT License](./LICENSE).
