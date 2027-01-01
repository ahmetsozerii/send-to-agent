"""Interactive CLI setup wizard, Worker URL detector, and phone shortcut exporter."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from send_to_agent.config import load_settings
from send_to_agent.content_extract import extract_resources_from_text
from send_to_agent.db import KnowledgeDatabase
from send_to_agent.downloader import download_media
from send_to_agent.inbox_client import InboxClient
from send_to_agent.media_extract import extract_media_context
from send_to_agent.mobile_export import write_android_import_file
from send_to_agent.qr_terminal import render_qr_terminal

WORKERS_DEV_URL_RE = re.compile(
    r"https://[a-z0-9][a-z0-9-]*\.[a-z0-9-]+\.workers\.dev",
    re.IGNORECASE,
)


def extract_worker_url_from_output(output: str) -> str:
    """Extract the deployed *.workers.dev URL from `cf deploy` stdout/stderr."""
    matches = WORKERS_DEV_URL_RE.findall(output)
    return matches[-1].rstrip("/") if matches else ""


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _write_env_file(
    env_path: Path,
    *,
    inbox_url: str,
    inbox_token: str,
    default_agent: str = "all",
    whisper_model: str = "small",
) -> None:
    content = (
        f"SEND_TO_AGENT_INBOX_URL={inbox_url.rstrip('/')}\n"
        f"SEND_TO_AGENT_INBOX_TOKEN={inbox_token}\n"
        f"SEND_TO_AGENT_DEFAULT_AGENT={default_agent}\n"
        f"SEND_TO_AGENT_WHISPER_MODEL={whisper_model}\n"
        "# Optional: browser cookies if a private post needs login (chrome, edge, firefox)\n"
        "# SEND_TO_AGENT_COOKIES_FROM_BROWSER=chrome\n"
    )
    env_path.write_text(content, encoding="utf-8")


def _print_agent_configs(
    mcp_dir: Path,
    *,
    target_client: str = "all",
    language: str = "en",
) -> None:
    is_tr = language.lower().startswith("tr")
    uv_bin = (shutil.which("uv") or "uv").replace("\\", "/")
    mcp_dir_posix = str(mcp_dir.resolve()).replace("\\", "/")

    clients: list[tuple[str, str, str]] = [
        ("antigravity", "Antigravity (~/.gemini/config/mcp_config.json)", "antigravity"),
        ("codex", "Codex (~/.codex/config.toml)", "codex"),
        ("claude", "Claude Code / Claude Desktop (mcp_config.json)", "claude"),
        ("cursor", "Cursor (~/.cursor/mcp.json)", "cursor"),
    ]
    selected = (
        [c for c in clients if c[0] == target_client]
        if target_client and target_client != "all"
        else clients
    )
    if not selected:
        selected = clients

    if is_tr:
        print("\n=== MCP Yapılandırma Bloğu ===")
        if target_client == "all":
            print(
                "İpucu: Aynı bilgisayarda birden fazla ajan kullanıyorsan her birinde "
                "SEND_TO_AGENT_DEFAULT_AGENT değerini farklı vererek videoları ayrı kanallara ayırabilirsin."
            )
    else:
        print("\n=== MCP Configuration Snippet ===")
        if target_client == "all":
            print(
                "Tip: Set SEND_TO_AGENT_DEFAULT_AGENT differently per AI agent to route videos separately."
            )

    for key, label, agent_slug in selected:
        print(f"\n--- {label} ---")
        if key == "codex":
            print(
                "[mcp_servers.send-to-agent]\n"
                f'command = "{uv_bin}"\n'
                f'args = ["run", "--directory", "{mcp_dir_posix}", "send-to-agent-mcp"]\n'
                f'env = {{ SEND_TO_AGENT_DEFAULT_AGENT = "{agent_slug}" }}'
            )
        else:
            snippet = {
                "mcpServers": {
                    "send-to-agent": {
                        "command": uv_bin,
                        "args": ["run", "--directory", mcp_dir_posix, "send-to-agent-mcp"],
                        "env": {"SEND_TO_AGENT_DEFAULT_AGENT": agent_slug},
                    }
                }
            }
            print(json.dumps(snippet, indent=2))


def _run_cf_deploy(worker_dir: Path, secrets_file: Path) -> tuple[int, str]:
    """Run `npx cf deploy` streaming output live while capturing text for URL auto-detection."""
    npx_bin = shutil.which("npx") or "npx"
    proc = subprocess.Popen(
        [npx_bin, "cf", "deploy", "--secrets-file", str(secrets_file)],
        cwd=worker_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines: list[str] = []
    assert proc.stdout is not None
    for line in proc.stdout:
        print(line, end="")
        lines.append(line)
    rc = proc.wait()
    return rc, "".join(lines)


def cmd_setup(args: argparse.Namespace) -> int:
    root = _repo_root()
    worker_dir = root / "worker"
    mcp_dir = root / "mcp-server"
    env_path = root / ".env"
    is_tr = args.lang.lower().startswith("tr")

    if is_tr:
        print("=== send-to-agent Kurulum Sihirbazı ===")
        print("Her kullanıcı kendi ücretsiz Cloudflare hesabına kurar ($0/ay).\n")
    else:
        print("=== send-to-agent Setup Wizard ===")
        print("Each user deploys to their OWN free Cloudflare account ($0/month).\n")

    settings = load_settings()
    token = args.token or settings.inbox_token or secrets.token_hex(32)
    inbox_url = (args.url or settings.inbox_url).strip().rstrip("/")

    if args.deploy and worker_dir.is_dir():
        print(
            "Adım 1: Kişisel Cloudflare Worker + D1 veritabanın yayınlanıyor..."
            if is_tr
            else "Step 1: Deploying your personal Cloudflare Worker + D1..."
        )
        secrets_file = worker_dir / ".secrets.json"
        try:
            secrets_file.write_text(json.dumps({"INGEST_TOKEN": token}), encoding="utf-8")
            rc, deploy_out = _run_cf_deploy(worker_dir, secrets_file)
            detected_url = extract_worker_url_from_output(deploy_out)
            if detected_url:
                inbox_url = detected_url
                print(
                    f"\n[OK] Worker URL otomatik algılandı: {inbox_url}"
                    if is_tr
                    else f"\n[OK] Auto-detected deployed Worker URL: {inbox_url}"
                )
            elif rc != 0:
                print(
                    "Cloudflare deploy tamamlanamadı. Önce `cd worker && npx cf auth login` çalıştırıp "
                    "ardından kurulumu tekrar deneyebilirsin."
                    if is_tr
                    else "Cloudflare deploy did not complete. Run `cd worker && npx cf auth login` first, "
                    "then re-run `send-to-agent setup --deploy`."
                )
        finally:
            secrets_file.unlink(missing_ok=True)

    if not inbox_url and not args.non_interactive:
        prompt = (
            "Yayınlanan Cloudflare Worker URL'sini gir (ör. https://send-to-agent-inbox.<sen>.workers.dev, atlamak için Enter): "
            if is_tr
            else "Enter your deployed Cloudflare Worker URL (e.g. https://send-to-agent-inbox.<you>.workers.dev, Enter to skip): "
        )
        inbox_url = input(prompt).strip().rstrip("/")

    _write_env_file(
        env_path,
        inbox_url=inbox_url,
        inbox_token=token,
        default_agent=args.agent,
        whisper_model=args.whisper_model,
    )
    print(
        f"Lokal yapılandırma kaydedildi: {env_path}"
        if is_tr
        else f"Saved local config to: {env_path}"
    )

    if inbox_url:
        pwa_quick_url = f"{inbox_url}/#token={token}"
        if is_tr:
            print("\n=== TELEFON KURULUMU (ÖNERİLEN — ANDROID PWA, UYGULAMA GEREKTİRMEZ!) ===")
            print("1. Telefon kamerasıyla aşağıdaki QR kodu okut veya Chrome'da kişisel bağlantıyı aç (token otomatik kaydolur ve adres çubuğundan silinir):")
            print(f"   {pwa_quick_url}")
            print("2. Açılan ekranda 'Install App' (veya Chrome menü → 'Ana Ekrana Ekle / Uygulamayı Yükle') seçeneğine dokun.")
            print("3. Artık Instagram, YouTube, TikTok, X, LinkedIn, Threads ve Reddit'te Paylaş → 'Ajanına Yolla' doğrudan görünecek!")
            print("   (GÜVENLİK: Bu bağlantıyı / QR kodu başkalarıyla paylaşma; kişisel token'ını içerir.)")
        else:
            print("\n=== PHONE SETUP (RECOMMENDED — ANDROID PWA, NO APP STORE NEEDED!) ===")
            print("1. Scan the QR code below with your phone camera or open this personal link in Android Chrome:")
            print(f"   {pwa_quick_url}")
            print("2. Tap 'Install App' (or Chrome menu → 'Add to Home screen / Install app').")
            print("3. 'Ajanına Yolla' now appears directly inside Instagram, YouTube, TikTok, X, LinkedIn, Threads & Reddit Share menus!")
            print("   (SECURITY: Keep this link & QR private — it contains your personal token.)")

        try:
            print("\n" + render_qr_terminal(pwa_quick_url) + "\n")
        except Exception:
            pass

        if not args.skip_android_json:
            out_name = (
                "ajanina-yolla-android.json"
                if is_tr
                else "send-to-agent-android.json"
            )
            out_path = Path(args.android_out) if args.android_out else (root / out_name)
            written = write_android_import_file(
                out_path,
                inbox_url=inbox_url,
                inbox_token=token,
                language=args.lang,
                mode=args.mode,
                agents=[a.strip() for a in args.agents.split(",") if a.strip()]
                if args.agents
                else None,
            )
            if is_tr:
                print(f"\nAlternatif Android HTTP Shortcuts dosyası da üretildi: {written}")
                print("(ÖNEMLİ: Kişisel token içerdiği için bu JSON dosyasını GitHub'a yükleme veya paylaşma!)")
            else:
                print(f"\nOptional Android HTTP Shortcuts JSON also exported: {written}")
                print("(IMPORTANT: Do NOT commit or share this JSON file publicly — it contains your personal token!)")

    if not shutil.which("ffmpeg"):
        print(
            "\n[Not] 'ffmpeg' bulunamadı. Video izleyemeyen ajanlar için keyframe (ekran görüntüsü) "
            "özelliğini kullanacaksan ücretsiz kurabilirsin: winget install Gyan.FFmpeg (Windows) / brew install ffmpeg (macOS)."
            if is_tr
            else "\n[Note] 'ffmpeg' was not found on PATH. Install it (free) if you want keyframe extraction "
            "for non-video agents: winget install Gyan.FFmpeg (Windows) / brew install ffmpeg (macOS)."
        )

    _print_agent_configs(mcp_dir, target_client=args.target_client, language=args.lang)
    return 0


def cmd_qr(args: argparse.Namespace) -> int:
    settings = load_settings()
    inbox_url = (args.url or settings.inbox_url).strip().rstrip("/")
    inbox_token = (args.token or settings.inbox_token).strip()
    if not inbox_url or not inbox_token:
        print(
            "Error: SEND_TO_AGENT_INBOX_URL and SEND_TO_AGENT_INBOX_TOKEN must be configured.",
            file=sys.stderr,
        )
        return 1
    pwa_url = f"{inbox_url}/#token={inbox_token}"
    print("Scan with your phone camera to connect Android PWA (keep private!):\n")
    print(render_qr_terminal(pwa_url))
    print(f"\nURL: {pwa_url}")
    return 0


async def _sync_once(
    *,
    agent: str = "",
    platform: str = "all",
    limit: int = 10,
    download_video: bool = True,
    extract_keyframes: bool = False,
    transcribe_audio: bool = False,
) -> tuple[int, int]:
    settings = load_settings()
    inbox = InboxClient(settings.inbox_url, settings.inbox_token)
    if not inbox.is_configured:
        raise RuntimeError(
            "Cloud inbox is not configured. Set SEND_TO_AGENT_INBOX_URL and SEND_TO_AGENT_INBOX_TOKEN."
        )
    db = KnowledgeDatabase(settings.db_path)
    effective_agent = agent.strip().lower() or settings.default_agent
    try:
        items = await inbox.list_items(
            status="unread",
            agent=effective_agent,
            platform=platform,
            limit=limit,
        )
        ok_count = 0
        err_count = 0
        for inbox_item in items:
            inbox_id = str(inbox_item["id"])
            url = str(inbox_item["url"])
            try:
                downloaded = await asyncio.to_thread(
                    download_media,
                    url,
                    settings.videos_dir,
                    download_video=download_video,
                    cookies_from_browser=settings.cookies_from_browser,
                    cookies_file=settings.cookies_file,
                    max_height=settings.max_video_height,
                    extract_subtitles=True,
                    subtitle_langs=settings.subtitle_langs,
                )
                transcript = downloaded.subtitle_transcript
                keyframes: list[str] = []
                if downloaded.video_path and (extract_keyframes or transcribe_audio):
                    ext = await asyncio.to_thread(
                        extract_media_context,
                        Path(downloaded.video_path),
                        settings.frames_dir,
                        do_keyframes=extract_keyframes,
                        do_transcribe=transcribe_audio,
                        whisper_model=settings.whisper_model,
                        existing_transcript=transcript,
                    )
                    keyframes = ext.keyframes
                    transcript = ext.transcript or transcript

                resources = extract_resources_from_text(
                    downloaded.title,
                    downloaded.caption,
                    transcript,
                    str(inbox_item.get("note") or ""),
                )
                db.upsert_item(
                    url=downloaded.canonical_url,
                    platform=downloaded.platform,
                    media_id=downloaded.media_id,
                    inbox_id=inbox_id,
                    target_agent=str(inbox_item.get("target_agent") or "all"),
                    intent=str(inbox_item.get("intent") or "apply"),
                    uploader=downloaded.uploader,
                    uploader_id=downloaded.uploader_id,
                    title=downloaded.title,
                    caption=downloaded.caption,
                    duration_sec=downloaded.duration_sec,
                    upload_date=downloaded.upload_date,
                    view_count=downloaded.view_count,
                    like_count=downloaded.like_count,
                    video_path=downloaded.video_path,
                    thumbnail_path=downloaded.thumbnail_path,
                    transcript=transcript,
                    keyframes=keyframes,
                    extracted_resources=resources,
                    starred=bool(inbox_item.get("starred", False)),
                    collection=str(inbox_item.get("collection") or ""),
                    user_note=str(inbox_item.get("note") or ""),
                    status="downloaded",
                )
                await inbox.update_item(
                    inbox_id,
                    status="downloaded",
                    uploader=downloaded.uploader,
                    caption=downloaded.caption[:2000],
                    extracted_resources=resources,
                )
                ok_count += 1
                print(f"[SYNC OK] [{downloaded.platform}] {downloaded.title or downloaded.canonical_url}")
            except Exception as exc:
                err_count += 1
                print(f"[SYNC ERR] {inbox_id} ({url}): {exc}", file=sys.stderr)
        return ok_count, err_count
    finally:
        await inbox.aclose()


def cmd_sync(args: argparse.Namespace) -> int:
    interval = max(10, int(args.interval))
    while True:
        try:
            ok_count, err_count = asyncio.run(
                _sync_once(
                    agent=args.agent,
                    platform=args.platform,
                    limit=args.limit,
                    download_video=not args.no_video,
                    extract_keyframes=args.keyframes,
                    transcribe_audio=args.transcribe,
                )
            )
            if ok_count or err_count or not args.watch:
                print(f"Sync complete: {ok_count} downloaded, {err_count} errors.")
        except Exception as exc:
            print(f"Sync error: {exc}", file=sys.stderr)
            if not args.watch:
                return 1
        if not args.watch:
            return 0
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            print("\nStopped sync watcher.")
            return 0


def cmd_export_android(args: argparse.Namespace) -> int:
    settings = load_settings()
    inbox_url = (args.url or settings.inbox_url).strip()
    inbox_token = (args.token or settings.inbox_token).strip()
    if not inbox_url or not inbox_token:
        print(
            "Error: SEND_TO_AGENT_INBOX_URL and SEND_TO_AGENT_INBOX_TOKEN must be configured "
            "(in .env or via --url / --token).",
            file=sys.stderr,
        )
        return 1

    out_name = (
        "ajanina-yolla-android.json"
        if args.lang.startswith("tr")
        else "send-to-agent-android.json"
    )
    out_path = Path(args.output) if args.output else (_repo_root() / out_name)
    agents = [a.strip() for a in args.agents.split(",") if a.strip()] if args.agents else None
    written = write_android_import_file(
        out_path,
        inbox_url=inbox_url,
        inbox_token=inbox_token,
        language=args.lang,
        mode=args.mode,
        agents=agents,
    )
    print(f"Exported Android HTTP Shortcuts file: {written}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="send-to-agent",
        description="Setup wizard, background sync, QR onboarding, and phone shortcut exporter for send-to-agent MCP.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser(
        "setup",
        help="Configure .env, optionally deploy Worker (auto-detecting URL), print PWA QR & MCP config",
    )
    p_setup.add_argument("--url", default="", help="Deployed Cloudflare Worker URL (auto-detected with --deploy)")
    p_setup.add_argument("--token", default="", help="Custom INGEST_TOKEN (auto-generated if omitted)")
    p_setup.add_argument("--agent", default="all", help="Default target_agent filter (default: all)")
    p_setup.add_argument(
        "--target-client",
        default="all",
        choices=["all", "antigravity", "codex", "claude", "cursor"],
        help="Show MCP config snippet for only the chosen AI agent (default: all)",
    )
    p_setup.add_argument("--whisper-model", default="small", help="Local faster-whisper model size")
    p_setup.add_argument("--lang", default="tr", choices=["tr", "en"], help="Wizard and phone shortcut language")
    p_setup.add_argument(
        "--mode",
        default="picker",
        choices=["picker", "separate"],
        help="HTTP Shortcuts export layout mode",
    )
    p_setup.add_argument("--agents", default="", help="Comma-separated agent list")
    p_setup.add_argument("--android-out", default="", help="Output path for optional Android HTTP Shortcuts JSON")
    p_setup.add_argument("--skip-android-json", action="store_true", help="Skip generating the HTTP Shortcuts JSON file")
    p_setup.add_argument("--deploy", action="store_true", help="Run Cloudflare Worker deploy automatically")
    p_setup.add_argument("--non-interactive", action="store_true", help="Skip interactive prompts")
    p_setup.set_defaults(func=cmd_setup)

    p_qr = sub.add_parser("qr", help="Print a scannable terminal QR code for Android PWA 1-tap onboarding")
    p_qr.add_argument("--url", default="", help="Override Worker URL")
    p_qr.add_argument("--token", default="", help="Override INGEST_TOKEN")
    p_qr.set_defaults(func=cmd_qr)

    p_sync = sub.add_parser(
        "sync",
        help="Pre-fetch unread cloud inbox videos & $0 subtitles locally (one-shot or --watch daemon)",
    )
    p_sync.add_argument("--watch", action="store_true", help="Continuously poll cloud inbox in background")
    p_sync.add_argument("--interval", type=int, default=60, help="Polling interval in seconds for --watch (default: 60)")
    p_sync.add_argument("--agent", default="", help="Filter by target agent (defaults to SEND_TO_AGENT_DEFAULT_AGENT)")
    p_sync.add_argument("--platform", default="all", help="Filter by platform (default: all)")
    p_sync.add_argument("--limit", type=int, default=10, help="Max items per sync cycle (default: 10)")
    p_sync.add_argument("--no-video", action="store_true", help="Fetch metadata & subtitles only without .mp4 binary")
    p_sync.add_argument("--keyframes", action="store_true", help="Also extract local ffmpeg keyframes")
    p_sync.add_argument("--transcribe", action="store_true", help="Run local faster-whisper fallback if subtitles absent")
    p_sync.set_defaults(func=cmd_sync)

    p_exp = sub.add_parser("export-android", help="Generate Android HTTP Shortcuts JSON import file")
    p_exp.add_argument("--output", "-o", default="", help="Output .json path")
    p_exp.add_argument("--url", default="", help="Override Worker URL")
    p_exp.add_argument("--token", default="", help="Override INGEST_TOKEN")
    p_exp.add_argument("--lang", default="tr", choices=["tr", "en"], help="Shortcut UI language")
    p_exp.add_argument("--mode", default="picker", choices=["picker", "separate"], help="Shortcut layout mode")
    p_exp.add_argument("--agents", default="", help="Comma-separated agent slugs")
    p_exp.set_defaults(func=cmd_export_android)

    args = parser.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
