<p align="center">
  <img src="./assets/logo.svg" alt="send-to-agent logo" width="128" height="128" />
</p>

<h1 align="center">send-to-agent</h1>

<p align="center">
  <strong>Teach your AI coding agents new tactics straight from your phone — in 1 tap.</strong><br/>
  Share any <strong>Instagram Reel, YouTube Short, TikTok, X, or LinkedIn video</strong> to your personal free Cloudflare inbox and let <strong>Antigravity, Codex, Claude Code, or Cursor</strong> study it and apply it to your project.
</p>

<p align="center">
  <a href="./README.tr.md">🇹🇷 Türkçe Rehber</a> •
  <a href="./docs/setup-guide.md">📱 Visual Mobile Setup Guide</a> •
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

You are scrolling Instagram, YouTube Shorts, TikTok, or X on your phone and spot an awesome AI workflow, prompt trick, library, or growth tactic you want to try in your codebase. Normally you bookmark it and forget it — or waste 15 minutes re-explaining the video to your AI agent.

With **`send-to-agent`**:
1. Tap **Share → Send to Agent** on your phone (and optionally pick which agent: **Antigravity, Codex, Claude Code, Cursor, or All**).
2. Sit down at your computer and tell your AI agent:
   > *"$send-to-agent inspect my latest video and research how we can apply the technique to our current project."*
3. Your agent downloads the video locally, watches it natively (or extracts **\$0 local Whisper speech transcripts + `ffmpeg` keyframes**), inspects your codebase, and hands you a concrete implementation plan — while archiving the tactic in a searchable SQLite FTS5 knowledge base.

---

## Features & \$0 Cost Guarantee

- **Multi-Platform Support:** Instagram Reels & Posts, YouTube Shorts & Videos, TikTok, X (Twitter), and LinkedIn.
- **100% Individual & Private (\$0/month):** Every user deploys to their **own** Cloudflare Free account (100,000 requests/day + D1 5M reads/day + `traces: false` so there are zero surprise fees). No central server ever sees your links.
- **Works with ALL AI Agents:**
  - **Video-native agents (Antigravity / Gemini):** Inspect the downloaded `.mp4` directly (frames + audio).
  - **Text/Image agents (Codex, Claude Code, Cursor, Windsurf):** Automatic **\$0 local `faster-whisper` audio transcription** + **`ffmpeg` keyframe screenshots** — zero OpenAI/cloud API fees!
- **Multi-Agent Routing from One Phone:** Use one phone and one Worker to send videos to **Antigravity**, **Codex**, **Claude Code**, or **Cursor** separately on the same computer (`target_agent` channel routing).
- **Zero-App Android Setup (Built-in PWA Share Target!):** Open your personal Worker URL in Android Chrome → tap **Install App** → **"Ajanına Yolla"** appears directly inside Instagram, YouTube, TikTok, X & LinkedIn Share menus with its own icon — **no Play Store app, no APK, no JSON transfer needed!** *(Android HTTP Shortcuts `.json` export and iOS manual Shortcuts guides are also included.)*
- **Built-in Web Dashboard & 1-Tap Auto-Send:** Visit your Worker URL (`https://send-to-agent-inbox.<you>.workers.dev/`) to browse your inbox, toggle 1-tap auto-send, or paste links from any device.

---

## 60-Second Quickstart

### Option 1: One-Line Bilingual Installer (Recommended)
Asks your language (**Turkish / English**), checks **Git**, **`uv`**, and **Node.js `22.19+` / `24.11+`**, installs dependencies (with optional \$0 local Whisper transcription), installs `SKILL.md`, deploys to **your own** free Cloudflare account, **auto-detects your Worker URL**, and prints your **1-tap Android PWA setup link** + MCP config snippet for your chosen AI agent:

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
Clone https://github.com/ahmetsozerii/send-to-agent and follow skills/send-to-agent/SKILL.md (Workflow B) to install the MCP server, deploy the Worker to my Cloudflare account, and export my Android HTTP Shortcuts JSON file.
```

### Option 3: Manual CLI Setup (3 Commands)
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
npm install
npx cf auth login

# 3. Run the interactive wizard (deploys Worker + D1, writes .env, exports Android JSON, prints MCP configs)
cd ../mcp-server
uv run send-to-agent setup --deploy --lang en
```

> **Next:** Send the generated `send-to-agent-android.json` file to your phone and follow the **[Visual Mobile Setup Guide](./docs/setup-guide.md)** (Android HTTP Shortcuts & iOS Shortcuts with direct store links).

---

## Prompts for Every AI Agent

| AI Agent | Example Prompt |
| :--- | :--- |
| **Codex** | `$send-to-agent use this skill to inspect the latest video I sent and research how we can apply the workflow to our current project` |
| **Antigravity** | `Check my send-to-agent inbox, watch the latest video, and propose how to apply it to this project` |
| **Claude Code** | `/send-to-agent check my latest sent video (extract transcript + keyframes) and research how to use that tactic in this repo` |
| **Cursor / Windsurf** | `Use the send-to-agent MCP tools to ingest my latest inbox video with keyframes + transcript and map it onto our codebase` |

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

When you share a video on your phone and pick **Claude Code**, only Claude sees it (while shares marked **All Agents** are visible to every agent).

---

## MCP Tools Reference

| Tool | Description |
| :--- | :--- |
| `get_setup_status` | Verifies local DB, `yt-dlp`, `ffmpeg`, `faster-whisper`, and Cloudflare Worker health |
| `list_inbox` | Lists unread/processed videos from your personal Cloudflare inbox (filterable by `agent` and `platform`) |
| `ingest_inbox_item` | Downloads `.mp4` + metadata (and optional local keyframes + Whisper transcript) and syncs status |
| `fetch_media` | Directly ingests any pasted URL without needing Cloudflare configured |
| `extract_media_context` | Runs `$0` local `ffmpeg` keyframes + `faster-whisper` transcription on an already downloaded video |
| `save_item_analysis` | Saves summary, tags, key points, and project-applicability notes to SQLite FTS5 + Cloudflare D1 |
| `search_knowledge` | Full-text search across all saved videos, transcripts, summaries, and project plans |
| `list_saved_items` | Lists archived videos filtered by status, platform, agent, or tag |
| `export_android_shortcut` | Exports a personalized, ready-to-import Android HTTP Shortcuts `.json` file |
| `mark_inbox_status` / `delete_inbox_item` | Archives or deletes items in the cloud inbox |

---

## Security & Privacy

- All cloud inbox endpoints require `Authorization: Bearer <INGEST_TOKEN>` verified with constant-time SHA-256 `crypto.subtle.timingSafeEqual`.
- `.env` and exported `*-android.json` files are `.gitignore`d by default — **never commit or share them publicly**.
- Licensed under the [MIT License](./LICENSE).
