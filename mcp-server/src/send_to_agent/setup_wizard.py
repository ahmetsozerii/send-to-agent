"""Interactive CLI setup wizard and phone shortcut exporter for send-to-agent."""

from __future__ import annotations

import argparse
import json
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

from send_to_agent.config import load_settings
from send_to_agent.mobile_export import write_android_import_file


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


def _print_agent_configs(mcp_dir: Path) -> None:
    uv_bin = shutil.which("uv") or "uv"
    mcp_dir_posix = str(mcp_dir.resolve()).replace("\\", "/")

    print("\n=== MCP Configuration Snippets ===")
    print("Tip: Set SEND_TO_AGENT_DEFAULT_AGENT differently per AI agent to route videos separately!")
    for label, agent_slug in [
        ("Antigravity (~/.gemini/config/mcp_config.json)", "antigravity"),
        ("Codex (~/.codex/config.toml)", "codex"),
        ("Claude Code / Claude Desktop", "claude"),
        ("Cursor (~/.cursor/mcp.json)", "cursor"),
    ]:
        print(f"\n--- {label} ---")
        if agent_slug == "codex":
            print(
                "[mcp_servers.send-to-agent]\n"
                f'command = "{uv_bin.replace(chr(92), "/")}"\n'
                f'args = ["run", "--directory", "{mcp_dir_posix}", "send-to-agent-mcp"]\n'
                f'env = {{ SEND_TO_AGENT_DEFAULT_AGENT = "{agent_slug}" }}'
            )
        else:
            snippet = {
                "mcpServers": {
                    "send-to-agent": {
                        "command": uv_bin.replace("\\", "/"),
                        "args": ["run", "--directory", mcp_dir_posix, "send-to-agent-mcp"],
                        "env": {"SEND_TO_AGENT_DEFAULT_AGENT": agent_slug},
                    }
                }
            }
            print(json.dumps(snippet, indent=2))


def cmd_setup(args: argparse.Namespace) -> int:
    root = _repo_root()
    worker_dir = root / "worker"
    mcp_dir = root / "mcp-server"
    env_path = root / ".env"

    print("=== send-to-agent Setup Wizard ===")
    print("Each user deploys to their OWN free Cloudflare account ($0/month).\n")

    settings = load_settings()
    token = args.token or settings.inbox_token or secrets.token_hex(32)
    inbox_url = args.url or settings.inbox_url

    if args.deploy and worker_dir.is_dir():
        print("Step 1: Deploying your personal Cloudflare Worker + D1...")
        secrets_file = worker_dir / ".secrets.json"
        try:
            secrets_file.write_text(json.dumps({"INGEST_TOKEN": token}), encoding="utf-8")
            subprocess.run(["npx", "cf", "auth", "whoami"], cwd=worker_dir, check=False)
            res = subprocess.run(
                ["npx", "cf", "deploy", "--secrets-file", str(secrets_file)],
                cwd=worker_dir,
                check=False,
            )
            if res.returncode != 0:
                print(
                    "Cloudflare deploy did not complete. Run `cd worker && npx cf auth login` first, "
                    "then re-run `send-to-agent setup --deploy`."
                )
        finally:
            secrets_file.unlink(missing_ok=True)

    if not inbox_url and not args.non_interactive:
        inbox_url = input(
            "Enter your deployed Cloudflare Worker URL (e.g. https://send-to-agent-inbox.<you>.workers.dev): "
        ).strip()

    _write_env_file(
        env_path,
        inbox_url=inbox_url,
        inbox_token=token,
        default_agent=args.agent,
        whisper_model=args.whisper_model,
    )
    print(f"Saved local config to: {env_path}")

    if inbox_url:
        out_name = (
            "ajanina-yolla-android.json"
            if args.lang.startswith("tr")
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
        print(f"\nGenerated Android HTTP Shortcuts import file:\n  {written}")
        print(
            "Send this file to your Android phone -> open HTTP Shortcuts -> Menu -> Import/Export -> Import from File."
        )
        print("IMPORTANT: Do NOT commit or share this JSON file publicly; it contains your personal token!")

    _print_agent_configs(mcp_dir)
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
        description="Setup wizard and phone shortcut exporter for send-to-agent MCP.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", help="Configure .env, optionally deploy Worker, and export Android JSON")
    p_setup.add_argument("--url", default="", help="Deployed Cloudflare Worker URL")
    p_setup.add_argument("--token", default="", help="Custom INGEST_TOKEN (auto-generated if omitted)")
    p_setup.add_argument("--agent", default="all", help="Default target_agent filter (default: all)")
    p_setup.add_argument("--whisper-model", default="small", help="Local faster-whisper model size")
    p_setup.add_argument("--lang", default="tr", choices=["tr", "en"], help="Phone shortcut UI language")
    p_setup.add_argument("--mode", default="picker", choices=["picker", "separate"], help="Single picker or separate shortcut per agent")
    p_setup.add_argument("--agents", default="", help="Comma-separated agent list (default: all,antigravity,codex,claude,cursor)")
    p_setup.add_argument("--android-out", default="", help="Output path for Android HTTP Shortcuts JSON")
    p_setup.add_argument("--deploy", action="store_true", help="Run Cloudflare Worker deploy automatically")
    p_setup.add_argument("--non-interactive", action="store_true", help="Skip interactive prompts")
    p_setup.set_defaults(func=cmd_setup)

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
