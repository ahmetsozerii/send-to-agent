"""Generator for verified Android HTTP Shortcuts import JSON files.

Matches the official Waboodoo/HTTP-Shortcuts ImportExport schema (version 92,
compatibilityVersion 90):
- Headers use `{key, value}`
- Select variables store `{"labels": [...], "values": [...]}` inside `data`
- Share variables set `isShareText: true`
- Placeholders reference variable UUIDs via `{{<uuid>}}`
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_AGENTS: list[tuple[str, str, str]] = [
    ("all", "All Agents (General)", "Tüm Ajanlar (Genel)"),
    ("antigravity", "Antigravity", "Antigravity"),
    ("codex", "Codex", "Codex"),
    ("claude", "Claude Code", "Claude Code"),
    ("cursor", "Cursor", "Cursor"),
]

AGENT_ICONS: dict[str, str] = {
    "all": "flat_color_rocket",
    "antigravity": "flat_color_rocket",
    "codex": "flat_color_terminal",
    "claude": "flat_color_brain",
    "cursor": "flat_color_code",
}


def build_android_http_shortcuts_json(
    *,
    inbox_url: str,
    inbox_token: str,
    language: str = "tr",
    mode: str = "picker",
    agents: list[str] | None = None,
) -> dict[str, Any]:
    """Build a ready-to-import HTTP Shortcuts JSON document.

    Args:
        inbox_url: User's personal Cloudflare Worker URL.
        inbox_token: User's personal INGEST_TOKEN.
        language: 'tr' (Turkish UI labels, e.g. 'Ajanına Yolla') or 'en' ('Send to Agent').
        mode: 'picker' (single shortcut with 1-tap agent chooser) or 'separate'
              (one dedicated shortcut per agent so users can tap directly).
        agents: Optional list of agent slugs (e.g. ['all', 'antigravity', 'codex', 'claude', 'cursor']).
    """
    clean_url = inbox_url.rstrip("/")
    is_tr = language.lower().startswith("tr")

    selected_agents: list[tuple[str, str]] = []
    known_map = {slug: (tr if is_tr else en) for slug, en, tr in DEFAULT_AGENTS}
    slugs = agents if agents else [slug for slug, _, _ in DEFAULT_AGENTS]
    for raw_slug in slugs:
        slug = raw_slug.strip().lower()
        if not slug:
            continue
        label = known_map.get(slug, slug.title())
        selected_agents.append((slug, label))
    if not selected_agents:
        selected_agents = [("all", "Tüm Ajanlar" if is_tr else "All Agents")]

    url_var_id = str(uuid.uuid4())
    agent_var_id = str(uuid.uuid4())
    category_id = str(uuid.uuid4())

    variables: list[dict[str, Any]] = [
        {
            "id": url_var_id,
            "key": "shared_media_url",
            "type": "constant",
            "value": "",
            "isShareText": True,
        }
    ]

    shortcuts: list[dict[str, Any]] = []

    if mode == "separate":
        for slug, label in selected_agents:
            sc_name = (
                f"{label} — Ajanına Yolla"
                if is_tr and slug != "all"
                else ("Ajanına Yolla" if is_tr else (f"Send to {label}" if slug != "all" else "Send to Agent"))
            )
            success_msg = (
                f"{label} gelen kutusuna yollandı!"
                if is_tr
                else f"Sent to {label} inbox!"
            )
            shortcuts.append(
                {
                    "id": str(uuid.uuid4()),
                    "executionType": "app",
                    "name": sc_name,
                    "description": (
                        "Instagram, YouTube, TikTok, X veya LinkedIn videosunu doğrudan ajanına yollar."
                        if is_tr
                        else "Send Instagram, YouTube, TikTok, X, or LinkedIn video straight to your AI agent."
                    ),
                    "iconName": AGENT_ICONS.get(slug, "flat_color_rocket"),
                    "method": "POST",
                    "url": f"{clean_url}/inbox?source=android&agent={slug}&intent=apply",
                    "requestBodyType": "custom_text",
                    "contentType": "text/plain",
                    "bodyContent": f"{{{{{url_var_id}}}}}",
                    "headers": [
                        {
                            "key": "Authorization",
                            "value": f"Bearer {inbox_token}",
                        }
                    ],
                    "responseHandling": {
                        "uiType": "toast",
                        "successOutput": "message",
                        "successMessage": success_msg,
                        "failureOutput": "detailed",
                    },
                }
            )
    else:
        variables.append(
            {
                "id": agent_var_id,
                "key": "target_agent",
                "type": "select",
                "title": "Hangi Ajana Yollansın?" if is_tr else "Send to which AI agent?",
                "data": json.dumps(
                    {
                        "labels": [label for _, label in selected_agents],
                        "values": [slug for slug, _ in selected_agents],
                    },
                    ensure_ascii=False,
                ),
                "rememberValue": False,
            }
        )
        shortcuts.append(
            {
                "id": str(uuid.uuid4()),
                "executionType": "app",
                "name": "Ajanına Yolla" if is_tr else "Send to Agent",
                "description": (
                    "Instagram, YouTube Shorts, TikTok, X veya LinkedIn videosunu seçtiğin yapay zeka ajanına yollar."
                    if is_tr
                    else "Send Instagram, YouTube Shorts, TikTok, X, or LinkedIn videos to your chosen AI agent."
                ),
                "iconName": "flat_color_rocket",
                "method": "POST",
                "url": f"{clean_url}/inbox?source=android&agent={{{{{agent_var_id}}}}}&intent=apply",
                "requestBodyType": "custom_text",
                "contentType": "text/plain",
                "bodyContent": f"{{{{{url_var_id}}}}}",
                "headers": [
                    {
                        "key": "Authorization",
                        "value": f"Bearer {inbox_token}",
                    }
                ],
                "responseHandling": {
                    "uiType": "toast",
                    "successOutput": "message",
                    "successMessage": (
                        "Ajanına yollandı!" if is_tr else "Sent to your AI agent!"
                    ),
                    "failureOutput": "detailed",
                },
            }
        )

    return {
        "version": 92,
        "compatibilityVersion": 90,
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "title": "Ajanına Yolla (send-to-agent)" if is_tr else "send-to-agent",
        "variables": variables,
        "categories": [
            {
                "id": category_id,
                "name": "Ajanına Yolla" if is_tr else "Send to Agent",
                "layoutType": "linear_list",
                "shortcuts": shortcuts,
            }
        ],
    }


def write_android_import_file(
    output_path: Path,
    *,
    inbox_url: str,
    inbox_token: str,
    language: str = "tr",
    mode: str = "picker",
    agents: list[str] | None = None,
) -> Path:
    """Write the Android HTTP Shortcuts import JSON file to disk."""
    payload = build_android_http_shortcuts_json(
        inbox_url=inbox_url,
        inbox_token=inbox_token,
        language=language,
        mode=mode,
        agents=agents,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    import os

    if os.name != "nt":
        try:
            os.chmod(output_path, 0o600)
        except OSError:
            pass
    return output_path.resolve()
