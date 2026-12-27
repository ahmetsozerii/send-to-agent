# Visual Mobile & Desktop Setup Guide

<p align="center">
  <img src="../assets/android-setup-steps.jpg" alt="Mobile Setup Overview" width="100%" />
</p>

## 0. System Requirements

- **Required for local MCP setup (Direct Link Mode — works without Cloudflare):**
  - **Git** (used by `install.ps1` / `install.sh` to clone the repo into `~/.send-to-agent/repo`)
  - **Python `>= 3.11`** and **`uv`**
- **Required ONLY for 24/7 Phone Inbox Mode:**
  - **Cloudflare account (free tier)** — deploys an isolated Worker + D1 database on your own account
  - **Node.js `^22.19.0 || ^24.11.0 || >=26.0.0`** and `npm` / `npx` (required by Cloudflare's `cf` CLI)
- **Optional — for agents that cannot watch `.mp4` natively (Codex, Claude Code, Cursor):**
  - **`ffmpeg` and `ffprobe`** on `PATH` — required for `.jpg` keyframe extraction (`extract_keyframes=True`, off by default) and stream merging in `yt-dlp`
  - **`faster-whisper`** (`uv sync --extra transcribe`) — optional Python extra for local `$0` speech-to-text (`transcribe_audio=True`, off by default; downloads a local model on first run)

---

## 1. Run the One-Line Installer (Computer)

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.ps1 | iex
```

**macOS / Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/ahmetsozerii/send-to-agent/main/install.sh | bash
```

The installer:
1. Lets you pick **Turkish or English** first,
2. Checks **Git**, **`uv`**, and **Node.js `22.19+` / `24.11+`**,
3. Clones the repo into `~/.send-to-agent/repo`,
4. Installs Python dependencies (with optional `$0` local Whisper for Codex / Claude Code / Cursor),
5. Deploys your personal Cloudflare Worker + D1 and **auto-detects your deployed Worker URL** (with manual fallback if needed),
6. Prints your **1-Tap Android PWA setup link** and the exact MCP config snippet for your chosen AI agent.

To re-run the wizard later:
```bash
cd ~/.send-to-agent/repo/mcp-server
uv run send-to-agent setup --deploy --lang en
```

---

## 2. Android Setup — Option A: Built-in PWA (Recommended, Zero Extra Apps!)

No Play Store download, no APK, no JSON file transfer required! Your personal Cloudflare Worker ships with a full **Progressive Web App (PWA) + Android Web Share Target**:

1. Copy the personal setup link printed by the setup wizard:
   `https://send-to-agent-inbox.<your-subdomain>.workers.dev/#token=<YOUR_TOKEN>`
   *(The `#token=...` hash fragment is never sent to any server; the page saves it in your phone's local storage and immediately removes it from the address bar.)*
2. Open that link in **Android Chrome**.
3. Tap the green **"Install App"** button at the top (or Chrome menu **`⋮` → Add to Home screen / Install app**).
4. Done! **"Ajanına Yolla"** now appears directly in your Android **Share** menu with its own icon!

### How to Share from Instagram, YouTube, TikTok, X, or LinkedIn
1. Tap **Share → More / Share to… → Ajanına Yolla**.
2. Tap your target AI agent (**All Agents / Antigravity / Codex / Claude Code / Cursor**), add an optional note, and tap **Send**.
3. *(Power-user tip)* Enable **"1-Tap Auto-Send"** on the dashboard if you want shared links to send automatically the instant you tap **Ajanına Yolla**!

> **Privacy Warning:** Keep your `#token=...` link and `.env` private — never share or commit them publicly.

---

## 3. Android Setup — Option B: HTTP Shortcuts (Alternative)

If you prefer a native background toast without opening a share screen, use open-source **HTTP Shortcuts**:
- **Google Play Store:** https://play.google.com/store/apps/details?id=ch.rmy.android.http_shortcuts
- **F-Droid (Open Source):** https://f-droid.org/packages/ch.rmy.android.http_shortcuts/

1. Transfer the exported `send-to-agent-android.json` file to your Android phone.
2. Open **HTTP Shortcuts** → **`☰` Menu → Import / Export → Import from File** → pick `send-to-agent-android.json`.
   *(Optional separate 1-tap shortcuts per agent: `uv run send-to-agent export-android --lang en --mode separate` from `~/.send-to-agent/repo/mcp-server`.)*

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
   cd ~/.send-to-agent/repo/mcp-server
   uv sync --extra transcribe
   ```
   - Runs locally on CPU with `$0` API cost; downloads the configured Whisper model (`small` by default) on first run.
