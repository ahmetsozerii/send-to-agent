# Visual Mobile & Desktop Setup Guide

<p align="center">
  <img src="../assets/android-setup-steps.jpg" alt="Android 60-Second Setup Guide" width="100%" />
</p>

## 1. Download the Free Mobile App

### Android
Install **HTTP Shortcuts** (100% free & open source, no ads):
- **Google Play Store:** https://play.google.com/store/apps/details?id=ch.rmy.android.http_shortcuts
- **F-Droid (Open Source):** https://f-droid.org/packages/ch.rmy.android.http_shortcuts/

### iOS (iPhone / iPad)
Install **Apple Shortcuts** (built-in on iOS, free):
- **App Store:** https://apps.apple.com/app/shortcuts/id915249334

---

## 2. Generate Your Personal Phone File (Computer)

Run the setup wizard on your computer (or ask your AI agent to run it for you):

```bash
cd mcp-server
uv run send-to-agent setup --deploy --lang en
```

This deploys **your own** free Cloudflare Worker (`send-to-agent-inbox`), creates your `.env`, and generates:
- `send-to-agent-android.json` *(contains your personal Worker URL + secret token + custom "Send to Agent" rocket icon + agent picker)*

> **Want separate 1-tap shortcuts per agent (zero popup)?**
> Run: `uv run send-to-agent export-android --lang en --mode separate`
> This creates dedicated shortcuts: **Send to Antigravity**, **Send to Codex**, **Send to Claude Code**, **Send to Cursor**.

> **Privacy Warning:** Keep `send-to-agent-android.json` private — do not upload it to GitHub or share it with others.

---

## 3. Import onto Android (15 Seconds)

1. Transfer `send-to-agent-android.json` to your Android phone (USB, Google Drive, Telegram Saved Messages, WhatsApp "Message Yourself", or Nearby Share).
2. Open **HTTP Shortcuts** on your phone.
3. Tap the top-left menu (**`☰`**) → **Import / Export** → **Import from File**.
4. Select `send-to-agent-android.json`.
5. Done! You will now see the **Send to Agent** shortcut with its rocket icon.

### How to Send Videos from Any App
1. Open **Instagram, YouTube, TikTok, X, or LinkedIn**.
2. Tap **Share → More / Share to… → HTTP Shortcuts → Send to Agent**.
3. Pick the target AI agent (**All Agents / Antigravity / Codex / Claude Code / Cursor**).
4. A toast confirmation appears: *"Sent to your AI agent!"*

---

## 4. iOS Shortcuts Setup (1 Minute)

1. Open **Shortcuts** → tap **`+`** → name it **Send to Agent**.
2. Tap `(i)` → enable **Show in Share Sheet** (accept **URLs** and **Text**).
3. Add actions in order:
   - *(Optional multi-agent picker)* **Choose from Menu** (`all`, `antigravity`, `codex`, `claude`, `cursor`) — or skip to default to `all`.
   - **Get Contents of URL**:
     - **URL:** `https://send-to-agent-inbox.<your-subdomain>.workers.dev/inbox?source=ios&agent=all&intent=apply`
     - **Method:** `POST`
     - **Headers:**
       - `Authorization`: `Bearer <YOUR_SEND_TO_AGENT_INBOX_TOKEN>`
       - `Content-Type`: `text/plain`
     - **Request Body:** `File` / plain text → **Shortcut Input**
   - **Show Notification:** `Sent to your AI agent!`

---

## 5. Free Local Transcript & Keyframes (For Codex, Claude Code, Cursor)

Agents like Antigravity can watch `.mp4` videos natively. For agents that only accept text + images (Codex, Claude Code, Cursor):

1. Install the optional free local transcription extra:
   ```bash
   cd mcp-server
   uv sync --extra transcribe
   ```
2. Make sure [ffmpeg](https://ffmpeg.org/download.html) is installed (Windows: `winget install Gyan.FFmpeg`, macOS: `brew install ffmpeg`, Linux: `sudo apt install ffmpeg`).
3. Cost: **\$0**. Everything runs locally on your CPU with open-source `faster-whisper` and `ffmpeg`.
