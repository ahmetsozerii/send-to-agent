# Mobile & Desktop Setup Guide (v1.9)

## 0. System Requirements

All source code, pinned dependency lockfiles, configuration templates, and setup scripts are bundled directly inside this package (`./mcp-server` and `./worker`) — **no remote clone or remote code download is performed**.

- **Required for local MCP setup (Direct Link Mode — works without Cloudflare):**
  - **Python `>= 3.11`** and **`uv`**
  - The bundled local `./mcp-server` directory (no remote repository download required)
- **Required ONLY for 24/7 Phone Inbox Mode (optional, strictly opt-in):**
  - **Cloudflare account (free tier)** — deploys an isolated Worker (`send-to-agent-inbox`) + D1 database (`send-to-agent-db`) on your own account
  - **Node.js `^22.19.0 || ^24.11.0 || >=26.0.0`** and `npm` / `npx` (required by Cloudflare's `cf` CLI using the bundled `./worker` directory)
- **Optional — for agents that cannot watch `.mp4` natively (Codex, Claude Code, Cursor):**
  - **`ffmpeg` and `ffprobe`** on `PATH` — required for `.jpg` keyframe extraction (`extract_keyframes=True`, off by default) and stream merging in `yt-dlp`
  - **`faster-whisper`** (`uv sync --frozen --no-dev --extra transcribe`) — optional Python extra for local `$0` speech-to-text (`transcribe_audio=True`, off by default; downloads a local model on first run)

---

## 1. Run the Bundled Local Installer (Computer)

Run the bundled installer directly from the extracted package root directory:

**Windows (PowerShell):**
```powershell
.\scripts\install.ps1
# Add -DeployCloudflare for optional 24/7 phone inbox:
.\scripts\install.ps1 -DeployCloudflare
```

**macOS / Linux:**
```bash
bash ./scripts/install.sh
# Add --deploy-cloudflare for optional 24/7 phone inbox:
bash ./scripts/install.sh --deploy-cloudflare
```

The installer:
1. Lets you pick **English or Turkish** first,
2. Checks **`uv`** (and **Node.js `22.19+` / `24.11+`** only if you opt into Cloudflare),
3. Uses the bundled local `./mcp-server` and `./worker` directories directly (no remote clone or remote code download),
4. Fast-installs pinned Python dependencies (`uv sync --frozen --no-dev`, with optional `$0` local Whisper for Codex / Claude Code / Cursor),
5. Optionally deploys your personal Cloudflare Worker + D1 (strictly opt-in `[y/N]` or `-DeployCloudflare` / `--deploy-cloudflare`) and **auto-detects your deployed Worker URL** (with manual fallback if needed),
6. Prints your **terminal QR code**, **1-Tap Android PWA setup link**, and the exact MCP config snippet for your chosen AI agent.

To re-run the wizard later from the package root:
```bash
cd ./mcp-server
uv run send-to-agent setup --deploy --lang en
```
*(On Windows PowerShell: `cd .\mcp-server`, then `uv run send-to-agent setup --deploy --lang en`.)*

---

## 2. Android Setup — Option A: Built-in PWA (Recommended, Zero Extra Apps!)

No Play Store download, no APK, no JSON file transfer required! Your personal Cloudflare Worker ships with a full **Progressive Web App (PWA) + Android Web Share Target**:

1. Scan the terminal QR code printed by `uv run send-to-agent qr` (or copy the personal setup link printed by the setup wizard):
   `https://send-to-agent-inbox.<your-subdomain>.workers.dev/#token=<YOUR_TOKEN>`
   *(The `#token=...` hash fragment is never sent to any server; the page saves it in your phone's local storage and immediately removes it from the address bar.)*
2. Open that link in **Android Chrome**.
3. Tap the green **"Install App"** button at the top (or Chrome menu **`⋮` → Add to Home screen / Install app**).
4. Done! **"Ajanına Yolla"** now appears directly in your Android **Share** menu with its own icon!

### How to Share from Instagram, YouTube, TikTok, X, LinkedIn, Threads, Reddit, GitHub, or Web Articles
1. Tap **Share → More / Share to… → Ajanına Yolla**.
2. Tap your target AI agent (**All Agents / Antigravity / Codex / Claude Code / Cursor**), add an optional note or collection, and tap **Send**.
3. *(Power-user tip)* Enable **"1-Tap Auto-Send"** on the dashboard if you want shared links to send automatically the instant you tap **Ajanına Yolla**!

> **Privacy Warning:** Keep your `#token=...` link and `.env` private — never share or commit them publicly.

---

## 3. Android Setup — Option B: HTTP Shortcuts (Alternative)

If you prefer a native background toast without opening a share screen, use open-source **HTTP Shortcuts**:
- **Google Play Store:** https://play.google.com/store/apps/details?id=ch.rmy.android.http_shortcuts
- **F-Droid (Open Source):** https://f-droid.org/packages/ch.rmy.android.http_shortcuts/

1. Transfer the exported `send-to-agent-android.json` file to your Android phone.
2. Open **HTTP Shortcuts** → **`☰` Menu → Import / Export → Import from File** → pick `send-to-agent-android.json`.
   *(Optional separate 1-tap shortcuts per agent: run `uv run send-to-agent export-android --lang en --mode separate` from `./mcp-server` or `.\mcp-server`.)*

---

## 4. iOS (iPhone / iPad) — Manual Apple Shortcuts Setup

iOS Safari does not support Android's `share_target` PWA API yet, so iOS uses Apple's built-in **Shortcuts** app (manual setup):
- **App Store:** https://apps.apple.com/app/shortcuts/id915249334

1. Open **Shortcuts** → tap **`+`** → name it **Send to Agent**.
2. Tap `(i)` → enable **Show in Share Sheet** (accept **URLs** and **Text**).
3. Add actions in order:
   - *(Optional)* **Choose from Menu** (`all`, `antigravity`, `codex`, `claude`, `cursor`) — or skip to default to `all`.
   - **Get Contents of URL**:
     - **URL:** `https://send-to-agent-inbox.<your-subdomain>.workers.dev/inbox?source=ios&agent=all&intent=apply`
     - **Method:** `POST`
     - **Headers:**
       - `Authorization`: `Bearer <YOUR_SEND_TO_AGENT_INBOX_TOKEN>`
       - `Content-Type`: `text/plain`
     - **Request Body:** `File` / plain text → **Shortcut Input**
   - **Show Notification:** `Sent to your AI agent!`

---

## 5. Optional Local Transcript & Keyframes (For Codex, Claude Code, Cursor)

1. **Keyframes (`ffmpeg` + `ffprobe`):**
   - Windows: `winget install Gyan.FFmpeg` • macOS: `brew install ffmpeg` • Linux: `sudo apt install ffmpeg`
2. **Speech-to-text transcripts (`faster-whisper`):**
   ```bash
   cd ./mcp-server
   uv sync --frozen --no-dev --extra transcribe
   ```
   *(On Windows PowerShell: `cd .\mcp-server`, then `uv sync --frozen --no-dev --extra transcribe`.)*
   - Runs locally on CPU with `$0` API cost; downloads the configured Whisper model (`small` by default) on first run.

---

## 6. v1.9 Lifecycle Commands (Local Scripts & CLI)

All upgrade, cleanup, uninstall, and daily utility commands run strictly from your local bundled scripts and `./mcp-server` CLI (zero remote downloads):

### Data-Preserving Upgrade
Backs up `knowledge.db` (+ WAL sidecars) and `.env` into `~/.send-to-agent/backups/`, keeps all saved videos and notes, migrates SQLite schema idempotently, and refreshes `SKILL.md` across detected agents:
- **macOS / Linux:** `bash ./scripts/upgrade.sh` *(add `--deploy-cloudflare` to also update your personal Worker while preserving D1)*
- **Windows (PowerShell):** `.\scripts\upgrade.ps1` *(add `-DeployCloudflare` to also update your personal Worker while preserving D1)*
- **Local CLI:**
  ```bash
  cd ./mcp-server
  uv run send-to-agent upgrade
  # Optional: uv run send-to-agent upgrade --source-dir <EXTRACTED_PACKAGE_DIR> --deploy-cloudflare
  ```

### Clear All Videos & Reclaim Storage / Memory
- **Local CLI (preview first):**
  ```bash
  cd ./mcp-server
  uv run send-to-agent clean --dry-run                 # Preview files & MB to be freed
  uv run send-to-agent clean --yes                     # Delete all .mp4/.jpg media files (keeps notes)
  uv run send-to-agent clean --all --cloud --yes       # Also reset SQLite DB (VACUUM) & clear cloud inbox
  ```
- **Via MCP tool:** Preview first with `purge_all_videos(delete_records=False, include_cloud=False, dry_run=True)`, then execute after confirmation with `purge_all_videos(delete_records=False, include_cloud=False, dry_run=False)` (set `delete_records=True` and/or `include_cloud=True` as needed).
- **Web Dashboard:** Click **Clear Inbox** (confirmation required) to empty your personal cloud inbox.

### 1-Click Full Uninstall
Removes all agent `SKILL.md` folders, cleans **only** the `"send-to-agent"` entry from detected MCP configs (saving `.bak` backups), removes `~/.send-to-agent`, and optionally deletes **only** `send-to-agent-inbox` + `send-to-agent-db` (never touching any other Cloudflare Workers or sites):
- **macOS / Linux:** `bash ./scripts/uninstall.sh` *(supports `--dry-run`, `--keep-data`, `--delete-cloudflare`, `--yes`)*
- **Windows (PowerShell):** `.\scripts\uninstall.ps1` *(supports `-DryRun`, `-KeepData`, `-DeleteCloudflare`, `-Yes`)*
- **Local CLI:**
  ```bash
  cd ./mcp-server
  uv run send-to-agent uninstall --dry-run
  uv run send-to-agent uninstall --yes
  # Preserve SQLite DB & videos:  uv run send-to-agent uninstall --keep-data --yes
  # Opt-in Cloudflare cleanup:    uv run send-to-agent uninstall --delete-cloudflare --yes
  ```

### Everyday Utilities
- **Terminal QR pairing:** `cd ./mcp-server && uv run send-to-agent qr` — reprints your scannable Android PWA setup QR code locally.
- **Background pre-fetch:** `cd ./mcp-server && uv run send-to-agent sync --watch` — pre-downloads unread phone shares locally so videos and transcripts are ready immediately.
- **All-videos digest (MCP):** Call `get_video_overview(include_cloud=True, output_format="markdown")` to see all shared videos, GitHub repos, and articles with key highlights in one view.
