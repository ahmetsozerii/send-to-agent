"""Interactive CLI setup wizard, Worker URL detector, and phone shortcut exporter."""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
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
from send_to_agent.lifecycle import (
    backup_user_data,
    migrate_knowledge_database,
    overlay_bundled_upgrade,
    preserve_legacy_env,
    remove_mcp_config_entries,
    sync_agent_skills,
)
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
    import os

    content = (
        f"SEND_TO_AGENT_INBOX_URL={inbox_url.rstrip('/')}\n"
        f"SEND_TO_AGENT_INBOX_TOKEN={inbox_token}\n"
        f"SEND_TO_AGENT_DEFAULT_AGENT={default_agent}\n"
        f"SEND_TO_AGENT_WHISPER_MODEL={whisper_model}\n"
        "# Optional: browser cookies if a private post needs login (chrome, edge, firefox)\n"
        "# SEND_TO_AGENT_COOKIES_FROM_BROWSER=chrome\n"
    )
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text(content, encoding="utf-8")
    if os.name != "nt":
        try:
            os.chmod(env_path, 0o600)
        except OSError:
            pass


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
    import os

    root = _repo_root()
    worker_dir = root / "worker"
    mcp_dir = root / "mcp-server"
    settings = load_settings()
    env_path = settings.data_dir / ".env"
    is_tr = args.lang.lower().startswith("tr")

    if is_tr:
        print("=== send-to-agent Kurulum Sihirbazı ===")
        print("Her kullanıcı kendi ücretsiz Cloudflare hesabına kurar ($0/ay).\n")
    else:
        print("=== send-to-agent Setup Wizard ===")
        print("Each user deploys to their OWN free Cloudflare account ($0/month).\n")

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
            if os.name != "nt":
                try:
                    os.chmod(secrets_file, 0o600)
                except OSError:
                    pass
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


def collect_uninstall_targets(
    home_dir: Path,
    data_dir: Path,
    *,
    keep_data: bool = False,
) -> list[Path]:
    """Return existing local skill and install paths belonging exclusively to send-to-agent."""
    home_resolved = home_dir.expanduser().resolve()
    data_resolved = data_dir.expanduser().resolve()

    candidates: list[Path] = [
        home_resolved / ".gemini" / "config" / "skills" / "send-to-agent",
        home_resolved / ".codex" / "skills" / "send-to-agent",
        home_resolved / ".claude" / "skills" / "send-to-agent",
        home_resolved / ".agents" / "skills" / "send-to-agent",
    ]

    # Guardrail: never remove the user's home directory or filesystem root.
    safe_data_dir = (
        data_resolved != home_resolved
        and len(data_resolved.parts) > 1
        and data_resolved.name.lower() in {".send-to-agent", "send-to-agent"}
        or (
            data_resolved != home_resolved
            and len(data_resolved.parts) > 1
            and "send-to-agent" in data_resolved.name.lower()
        )
    )
    if safe_data_dir and data_resolved.exists():
        if keep_data:
            for sub in (
                data_resolved / "repo",
                data_resolved / ".env",
                data_resolved / "ajanina-yolla-android.json",
                data_resolved / "send-to-agent-android.json",
            ):
                candidates.append(sub)
            backups_dir = data_resolved / "backups"
            if backups_dir.is_dir():
                for env_bak in backups_dir.glob("pre-upgrade-*/.env"):
                    candidates.append(env_bak)
        else:
            candidates.append(data_resolved)

    targets: list[Path] = []
    seen: set[Path] = set()
    for path in candidates:
        if path.exists() and path not in seen:
            seen.add(path)
            targets.append(path)
    return targets


def run_uninstall(
    *,
    home_dir: Path | None = None,
    data_dir: Path | None = None,
    keep_data: bool = False,
    dry_run: bool = False,
) -> dict[str, list[str]]:
    """Remove local send-to-agent skill and installation files (or preview with dry_run=True)."""
    resolved_home = (home_dir or Path.home()).expanduser().resolve()
    resolved_data = (data_dir or (resolved_home / ".send-to-agent")).expanduser().resolve()
    targets = collect_uninstall_targets(resolved_home, resolved_data, keep_data=keep_data)

    removed: list[str] = []
    failed: list[str] = []
    for target in targets:
        if dry_run:
            removed.append(str(target))
            continue
        try:
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            else:
                target.unlink()
            removed.append(str(target))
        except Exception as exc:
            failed.append(f"{target}: {exc}")

    return {"targets": [str(t) for t in targets], "removed": removed, "failed": failed}


def _delete_isolated_cloudflare_resources(worker_dir: Path, is_tr: bool) -> None:
    """Delete ONLY the isolated send-to-agent-inbox Worker and send-to-agent-db D1 database."""
    if not (worker_dir / "package.json").exists():
        print(
            "[UYARI] worker/ klasörü bulunamadı; Cloudflare kaynaklarını Cloudflare panelinden "
            "(yalnızca 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1) silebilirsin."
            if is_tr
            else "[WARN] worker/ directory not found; delete only 'send-to-agent-inbox' Worker "
            "and 'send-to-agent-db' D1 in your Cloudflare Dashboard."
        )
        return

    print(
        "\nCloudflare'dan yalnızca izole 'send-to-agent-inbox' Worker ve 'send-to-agent-db' D1 siliniyor..."
        if is_tr
        else "\nDeleting ONLY isolated 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1..."
    )
    npx_bin = shutil.which("npx") or "npx"
    res_worker = subprocess.run(
        [npx_bin, "cf", "workers", "delete", "send-to-agent-inbox"],
        cwd=str(worker_dir),
        check=False,
    )
    if res_worker.returncode != 0:
        print(
            "  (Not: 'send-to-agent-inbox' Worker zaten silinmiş veya oturum açık değil olabilir.)"
            if is_tr
            else "  (Note: 'send-to-agent-inbox' Worker may already be deleted or not authenticated.)"
        )

    res_d1 = subprocess.run(
        [npx_bin, "cf", "d1", "delete", "send-to-agent-db"],
        cwd=str(worker_dir),
        check=False,
    )
    if res_d1.returncode != 0:
        print(
            "  (Not: 'send-to-agent-db' D1 veritabanını gerekirse Cloudflare Dashboard -> D1 ekranından silebilirsin.)"
            if is_tr
            else "  (Note: If needed, delete 'send-to-agent-db' from Cloudflare Dashboard -> D1.)"
        )


def cmd_uninstall(args: argparse.Namespace) -> int:
    settings = load_settings()
    is_tr = args.lang.startswith("tr")
    home_dir = Path.home()
    data_dir = settings.data_dir

    targets = collect_uninstall_targets(home_dir, data_dir, keep_data=args.keep_data)
    mcp_preview = (
        {"cleaned": [], "errors": []}
        if args.keep_mcp_config
        else remove_mcp_config_entries(home_dir, dry_run=True)
    )
    print("\n" + "=" * 66)
    print(
        "  send-to-agent — Tek Tıkla Tam Kaldırma (Full Uninstall)"
        if is_tr
        else "  send-to-agent — 1-Click Full Uninstaller"
    )
    print("=" * 66)

    if not targets and not mcp_preview["cleaned"]:
        print(
            "\nSilinecek lokal send-to-agent skill, MCP ayarı veya kurulum dosyası bulunamadı."
            if is_tr
            else "\nNo local send-to-agent skill, MCP entry, or installation files were found."
        )
    else:
        if targets:
            print(
                "\nAşağıdaki lokal send-to-agent dosya/klasörleri kaldırılacak:"
                if is_tr
                else "\nThe following local send-to-agent files/directories will be removed:"
            )
            for t in targets:
                print(f"  - {t}")
        if mcp_preview["cleaned"]:
            print(
                "\nAşağıdaki ajan MCP ayarlarından yalnızca 'send-to-agent' bloğu kaldırılacak (.bak yedeği alınır):"
                if is_tr
                else "\nOnly the 'send-to-agent' entry will be removed from these MCP configs (.bak backup created):"
            )
            for cfg in mcp_preview["cleaned"]:
                print(f"  - {cfg}")
        if args.keep_data:
            print(
                "\n(--keep-data aktif: SQLite bilgi bankası ve indirilen videolar korunacak.)"
                if is_tr
                else "\n(--keep-data active: SQLite knowledge DB and downloaded videos will be preserved.)"
            )

    if args.dry_run:
        print(
            "\n[DRY-RUN] Hiçbir dosya silinmedi veya değiştirilmedi."
            if is_tr
            else "\n[DRY-RUN] No files were deleted or modified."
        )
        return 0

    if not args.yes and (targets or mcp_preview["cleaned"]):
        prompt_msg = (
            "\nDevam edip yukarıdaki tüm send-to-agent bileşenlerini kaldırmak istiyor musun? [e/H]: "
            if is_tr
            else "\nProceed with removing all send-to-agent components listed above? [y/N]: "
        )
        answer = input(prompt_msg).strip().lower()
        if answer not in {"y", "yes", "e", "evet"}:
            print("İptal edildi." if is_tr else "Cancelled.")
            return 0

    # Handle optional isolated Cloudflare deletion BEFORE deleting ~/.send-to-agent/repo/worker
    should_delete_cf = bool(args.delete_cloudflare)
    if not should_delete_cf and not args.yes:
        cf_prompt = (
            "\nOpsiyonel: Kendi Cloudflare hesabındaki 'send-to-agent-inbox' Worker ve "
            "'send-to-agent-db' D1 de silinsin mi? (Diğer sitelerine dokunmaz) [e/H]: "
            if is_tr
            else "\nOptional: Also delete 'send-to-agent-inbox' Worker and 'send-to-agent-db' D1 "
            "from your Cloudflare account? (Never touches other sites) [y/N]: "
        )
        cf_ans = input(cf_prompt).strip().lower()
        should_delete_cf = cf_ans in {"y", "yes", "e", "evet"}

    if should_delete_cf:
        _delete_isolated_cloudflare_resources(_repo_root() / "worker", is_tr)

    if not args.keep_mcp_config:
        mcp_res = remove_mcp_config_entries(home_dir, dry_run=False)
        if mcp_res["cleaned"]:
            print(
                "\nMCP ayarlarından 'send-to-agent' temizlendi (.bak yedeği oluşturuldu):"
                if is_tr
                else "\nRemoved 'send-to-agent' from MCP configs (.bak backup created):"
            )
            for cfg in mcp_res["cleaned"]:
                print(f"  ✓ {cfg}")
        for err in mcp_res["errors"]:
            print(f"  ! {err}", file=sys.stderr)

    result = run_uninstall(
        home_dir=home_dir,
        data_dir=data_dir,
        keep_data=args.keep_data,
        dry_run=False,
    )
    if result["removed"]:
        print("\nKaldırıldı:" if is_tr else "\nRemoved:")
        for item in result["removed"]:
            print(f"  ✓ {item}")
    if result["failed"]:
        print("\nKaldırılamayanlar:" if is_tr else "\nFailed to remove:", file=sys.stderr)
        for err in result["failed"]:
            print(f"  ! {err}", file=sys.stderr)

    print("\n" + "-" * 66)
    if is_tr:
        print("Tamamlandı! İsteğe bağlı son kontroller:")
        print("  1. Telefonuna 'Ajanına Yolla' PWA'yı yüklediysen normal uygulama gibi kaldır.")
        print("  2. Proje içine ürettiğin skill varsa .agents/skills/<isim> veya .cursor/rules/<isim>.mdc dosyasını silebilirsin.")
    else:
        print("Done! Optional final checks:")
        print("  1. If you installed the 'Ajanına Yolla' / 'Send to Agent' PWA on your phone, uninstall it like any app.")
        print("  2. Remove any project skills you generated under .agents/skills/<name> or .cursor/rules/<name>.mdc.")
    print("-" * 66 + "\n")
    return 1 if result["failed"] else 0


def cmd_clean(args: argparse.Namespace) -> int:
    settings = load_settings()
    is_tr = args.lang.startswith("tr")
    db = KnowledgeDatabase(settings.db_path)

    preview = db.purge_all_media(
        videos_dir=settings.videos_dir,
        frames_dir=settings.frames_dir,
        delete_records=args.all,
        dry_run=True,
    )
    print("\n" + "=" * 66)
    print(
        "  send-to-agent — Video & Bellek Temizleyici (Clean / Purge)"
        if is_tr
        else "  send-to-agent — Video & Storage Cleaner (Clean / Purge)"
    )
    print("=" * 66)
    if is_tr:
        print(f"  Silinecek medya dosyası : {preview['files_removed']} dosya ({preview['freed_mb']} MB)")
        if args.all:
            print(f"  Silinecek DB kaydı      : {preview['records_deleted']} kayıt (+ SQLite VACUUM)")
        else:
            print(f"  Korunacak özet/not      : {preview['records_preserved']} kayıt (yalnızca video/kare dosyaları silinir)")
        if args.cloud:
            print("  Bulut gelen kutusu      : Kişisel Cloudflare gelen kutusu da temizlenecek")
    else:
        print(f"  Media files to delete   : {preview['files_removed']} files ({preview['freed_mb']} MB)")
        if args.all:
            print(f"  DB records to delete    : {preview['records_deleted']} records (+ SQLite VACUUM)")
        else:
            print(f"  Summaries preserved     : {preview['records_preserved']} records (only .mp4/.jpg files deleted)")
        if args.cloud:
            print("  Cloud inbox             : Personal Cloudflare inbox will also be cleared")

    if args.dry_run:
        print(
            "\n[DRY-RUN] Hiçbir video veya kayıt silinmedi."
            if is_tr
            else "\n[DRY-RUN] No videos or records were deleted."
        )
        return 0

    if not args.yes:
        ans = input(
            "\nDevam edip belleği/diski temizlemek istiyor musun? [e/H]: "
            if is_tr
            else "\nProceed with clearing videos and reclaiming storage? [y/N]: "
        ).strip().lower()
        if ans not in {"y", "yes", "e", "evet"}:
            print("İptal edildi." if is_tr else "Cancelled.")
            return 0

    cleaned = db.purge_all_media(
        videos_dir=settings.videos_dir,
        frames_dir=settings.frames_dir,
        delete_records=args.all,
        dry_run=False,
    )
    if is_tr:
        print(f"\n✓ {cleaned['files_removed']} dosya silindi ({cleaned['freed_mb']} MB boşaltıldı).")
        if cleaned["vacuumed"]:
            print(f"✓ {cleaned['records_deleted']} DB kaydı temizlendi ve SQLite VACUUM tamamlandı.")
    else:
        print(f"\n✓ Removed {cleaned['files_removed']} files ({cleaned['freed_mb']} MB freed).")
        if cleaned["vacuumed"]:
            print(f"✓ Deleted {cleaned['records_deleted']} DB records and ran SQLite VACUUM.")

    if args.cloud:
        inbox = InboxClient(settings.inbox_url, settings.inbox_token)
        if inbox.is_configured:
            try:
                deleted_cloud = asyncio.run(inbox.clear_items())
                print(
                    f"✓ Bulut gelen kutusundan {deleted_cloud} kayıt silindi."
                    if is_tr
                    else f"✓ Cleared {deleted_cloud} items from cloud inbox."
                )
            except Exception as exc:
                print(f"[WARN] Cloud clear failed: {exc}", file=sys.stderr)
                return 1
        else:
            print(
                "  (Bulut gelen kutusu yapılandırılmamış, atlandı.)"
                if is_tr
                else "  (Cloud inbox not configured, skipped.)"
            )
    return 0


def cmd_upgrade(args: argparse.Namespace) -> int:
    settings = load_settings()
    is_tr = args.lang.startswith("tr")
    home_dir = Path.home()
    data_dir = settings.data_dir
    repo_dir = _repo_root()

    print("\n" + "=" * 66)
    print(
        "  send-to-agent — Veri Korumalı Güncelleme (Upgrade)"
        if is_tr
        else "  send-to-agent — Data-Preserving Upgrade"
    )
    print("=" * 66)

    migrated_env = preserve_legacy_env(repo_dir, data_dir)
    if migrated_env:
        print(
            f"✓ Eski repo/.env korundu ve şuraya taşındı: {migrated_env}"
            if is_tr
            else f"✓ Preserved legacy repo/.env at: {migrated_env}"
        )

    if not args.skip_backup:
        backup_dir = backup_user_data(data_dir)
        if backup_dir:
            print(
                f"✓ Mevcut videolar/DB/.env yedeği alındı: {backup_dir}"
                if is_tr
                else f"✓ Backed up existing DB/.env to: {backup_dir}"
            )

    if args.source_dir:
        updated_parts = overlay_bundled_upgrade(Path(args.source_dir), repo_dir)
        print(
            f"✓ Yeni paket dosyaları uygulandı: {', '.join(updated_parts)}"
            if is_tr
            else f"✓ Applied bundled upgrade files: {', '.join(updated_parts)}"
        )
    elif not args.skip_git and (repo_dir / ".git").exists():
        if not args.yes:
            dirty_check = subprocess.run(
                ["git", "-C", str(repo_dir), "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=False,
            )
            if dirty_check.stdout.strip():
                ans = input(
                    "\nRepo içinde yerel değişiklikler var; güncelleme bu yerel değişiklikleri sıfırlayacak "
                    "(videolar ve .env korunur). Devam edilsin mi? [e/H]: "
                    if is_tr
                    else "\nLocal changes detected in repo; upgrading will reset repo files "
                    "(your videos, DB, and .env stay safe). Continue? [y/N]: "
                ).strip().lower()
                if ans not in {"y", "yes", "e", "evet"}:
                    print("İptal edildi." if is_tr else "Cancelled.")
                    return 0
        print(
            "GitHub'dan son sürüm çekiliyor (eski sürüm çakışmaları temizlenerek)..."
            if is_tr
            else "Fetching latest version from GitHub (cleanly resolving old conflicts)..."
        )
        subprocess.run(["git", "-C", str(repo_dir), "fetch", "--depth", "1", "origin", "main"], check=True)
        subprocess.run(["git", "-C", str(repo_dir), "reset", "--hard", "origin/main"], check=True)
        subprocess.run(["git", "-C", str(repo_dir), "clean", "-fd", "-e", ".env"], check=False)

    if not args.skip_sync:
        keep_whisper = bool(args.with_transcribe) or (
            not args.no_transcribe and importlib.util.find_spec("faster_whisper") is not None
        )
        mcp_dir = repo_dir / "mcp-server"
        if (mcp_dir / "pyproject.toml").is_file() and shutil.which("uv"):
            sync_cmd = [shutil.which("uv") or "uv", "sync", "--frozen", "--no-dev"]
            if keep_whisper:
                sync_cmd.extend(["--extra", "transcribe"])
            subprocess.run(sync_cmd, cwd=str(mcp_dir), check=True)

    mig = migrate_knowledge_database(settings.db_path)
    print(
        f"✓ Veritabanı şeması güncellendi — korunan eski video/kayıt sayısı: {mig['preserved_items']}"
        if is_tr
        else f"✓ Database schema migrated — preserved existing videos/items: {mig['preserved_items']}"
    )

    skill_src = repo_dir / "skills" / "send-to-agent" / "SKILL.md"
    if not skill_src.is_file():
        skill_src = repo_dir / "SKILL.md"
    synced_skills = sync_agent_skills(skill_src, home_dir)
    if synced_skills:
        print(
            "✓ Ajan SKILL.md dosyaları yeni sürüme güncellendi:"
            if is_tr
            else "✓ Updated agent SKILL.md files:"
        )
        for p in synced_skills:
            print(f"  - {p}")

    if args.deploy_cloudflare:
        worker_dir = repo_dir / "worker"
        if (worker_dir / "package.json").is_file():
            print(
                "\nCloudflare Worker güncelleniyor (mevcut D1 verileri korunur)..."
                if is_tr
                else "\nUpgrading Cloudflare Worker (preserving existing D1 data)..."
            )
            npm_bin = shutil.which("npm") or "npm"
            npx_bin = shutil.which("npx") or "npx"
            subprocess.run(
                [npm_bin, "ci", "--prefer-offline", "--no-audit", "--no-fund"],
                cwd=str(worker_dir),
                check=True,
            )
            subprocess.run([npx_bin, "cf", "deploy"], cwd=str(worker_dir), check=True)

    print(
        "\n✓ Güncelleme tamamlandı! Eski videoların ve ayarların yeni sürümde aynen hazır.\n"
        if is_tr
        else "\n✓ Upgrade complete! All previous videos and settings are preserved in the new version.\n"
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="send-to-agent",
        description="Setup wizard, data-preserving upgrader, video/cache cleaner, background sync, QR onboarding, and 1-click uninstaller for send-to-agent MCP.",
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

    p_up = sub.add_parser(
        "upgrade",
        help="Upgrade send-to-agent cleanly while backing up and preserving all existing videos, DB, and .env",
    )
    p_up.add_argument("--source-dir", default="", help="Optional extracted package directory (for ZIP/Agensi upgrades)")
    p_up.add_argument("--deploy-cloudflare", action="store_true", help="Also upgrade personal Cloudflare Worker (preserves D1)")
    p_up.add_argument("--with-transcribe", action="store_true", help="Include local faster-whisper extra during upgrade")
    p_up.add_argument("--no-transcribe", action="store_true", help="Skip local faster-whisper extra during upgrade")
    p_up.add_argument("--skip-git", action="store_true", help="Skip git fetch/reset (already updated externally)")
    p_up.add_argument("--skip-sync", action="store_true", help="Skip uv sync step")
    p_up.add_argument("--skip-backup", action="store_true", help="Skip creating pre-upgrade backup (already backed up)")
    p_up.add_argument("--yes", "-y", action="store_true", help="Non-interactive mode")
    p_up.add_argument("--lang", default="tr", choices=["tr", "en"], help="Output language")
    p_up.set_defaults(func=cmd_upgrade)

    p_clean = sub.add_parser(
        "clean",
        aliases=["purge"],
        help="Delete downloaded videos & keyframes to reclaim disk/memory (add --all to reset DB, --cloud for inbox)",
    )
    p_clean.add_argument("--all", action="store_true", help="Also delete all local SQLite records and run VACUUM")
    p_clean.add_argument("--cloud", action="store_true", help="Also clear all items from personal Cloudflare inbox")
    p_clean.add_argument("--dry-run", action="store_true", help="Preview files and MB to be freed without deleting")
    p_clean.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompts")
    p_clean.add_argument("--lang", default="tr", choices=["tr", "en"], help="Output language")
    p_clean.set_defaults(func=cmd_clean)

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

    p_un = sub.add_parser(
        "uninstall",
        help="1-click full uninstall: removes skill files, MCP config entries (.bak backup), local files, and optional isolated Cloudflare resources",
    )
    p_un.add_argument("--keep-data", action="store_true", help="Preserve SQLite knowledge DB and downloaded videos")
    p_un.add_argument("--keep-mcp-config", action="store_true", help="Do not modify agent MCP config files")
    p_un.add_argument("--dry-run", action="store_true", help="Preview everything to be removed without deleting")
    p_un.add_argument(
        "--delete-cloudflare",
        action="store_true",
        help="Also delete ONLY isolated send-to-agent-inbox Worker and send-to-agent-db D1",
    )
    p_un.add_argument("--yes", "-y", action="store_true", help="Skip confirmation prompts")
    p_un.add_argument("--lang", default="tr", choices=["tr", "en"], help="Output language")
    p_un.set_defaults(func=cmd_uninstall)

    args = parser.parse_args()
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
