"""Async HTTP client for the personal Cloudflare Workers Inbox API."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

_INBOX_ID_RE = re.compile(r"^[A-Za-z0-9-]+$")


def _validate_inbox_id(inbox_id: str) -> str:
    clean = inbox_id.strip()
    if not clean or not _INBOX_ID_RE.match(clean):
        raise ValueError(
            f"Invalid inbox_id {inbox_id!r}: must match ^[A-Za-z0-9-]+$."
        )
    return quote(clean, safe="")


class InboxNotConfiguredError(RuntimeError):
    """Raised when SEND_TO_AGENT_INBOX_URL or SEND_TO_AGENT_INBOX_TOKEN is missing."""


class InboxClient:
    """Client for the user's personal send-to-agent Cloudflare Worker."""

    def __init__(self, base_url: str, token: str, *, timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url and self.token)

    def _require_configured(self) -> None:
        if not self.is_configured:
            raise InboxNotConfiguredError(
                "Cloud inbox is not configured yet. Run `send-to-agent setup` or set "
                "SEND_TO_AGENT_INBOX_URL and SEND_TO_AGENT_INBOX_TOKEN in .env "
                "(or use `fetch_media` directly for pasted links)."
            )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def health(self) -> dict[str, Any]:
        if not self.base_url:
            return {"ok": False, "error": "SEND_TO_AGENT_INBOX_URL is not set"}
        client = self._get_client()
        resp = await client.get(f"{self.base_url}/health")
        resp.raise_for_status()
        return dict(resp.json())

    async def get_stats(self) -> dict[str, Any]:
        self._require_configured()
        client = self._get_client()
        resp = await client.get(f"{self.base_url}/inbox/stats", headers=self._headers())
        resp.raise_for_status()
        return dict(resp.json())

    async def list_items(
        self,
        *,
        status: str = "unread",
        agent: str = "all",
        agent_exact: bool = False,
        platform: str = "all",
        q: str = "",
        starred_only: bool = False,
        collection: str = "",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        self._require_configured()
        params: dict[str, Any] = {"limit": max(1, min(limit, 100))}
        if status and status != "all":
            params["status"] = status
        if agent and agent != "all":
            params["agent"] = agent
        if agent_exact:
            params["agent_exact"] = "true"
        if platform and platform != "all":
            params["platform"] = platform
        if q.strip():
            params["q"] = q.strip()
        if starred_only:
            params["starred"] = "true"
        if collection.strip() and collection.strip().lower() != "all":
            params["collection"] = collection.strip()

        client = self._get_client()
        resp = await client.get(
            f"{self.base_url}/inbox",
            headers=self._headers(),
            params=params,
        )
        resp.raise_for_status()
        return list(resp.json().get("items", []))

    async def get_item(self, inbox_id: str) -> dict[str, Any]:
        self._require_configured()
        safe_id = _validate_inbox_id(inbox_id)
        client = self._get_client()
        resp = await client.get(
            f"{self.base_url}/inbox/{safe_id}",
            headers=self._headers(),
        )
        resp.raise_for_status()
        return dict(resp.json()["item"])

    async def push_item(
        self,
        *,
        url: str,
        note: str = "",
        target_agent: str = "all",
        intent: str = "apply",
        collection: str = "",
        starred: bool = False,
        source: str = "mcp",
    ) -> dict[str, Any]:
        self._require_configured()
        client = self._get_client()
        resp = await client.post(
            f"{self.base_url}/inbox",
            headers=self._headers(),
            json={
                "url": url,
                "note": note,
                "target_agent": target_agent,
                "intent": intent,
                "collection": collection,
                "starred": starred,
                "source": source,
            },
        )
        resp.raise_for_status()
        return dict(resp.json()["item"])

    async def update_item(
        self,
        inbox_id: str,
        *,
        status: str | None = None,
        target_agent: str | None = None,
        intent: str | None = None,
        summary: str | None = None,
        key_points: str | None = None,
        project_applicability: str | None = None,
        tags: str | None = None,
        collection: str | None = None,
        starred: bool | None = None,
        extracted_resources: dict[str, list[str]] | None = None,
        uploader: str | None = None,
        caption: str | None = None,
    ) -> dict[str, Any]:
        self._require_configured()
        safe_id = _validate_inbox_id(inbox_id)
        payload: dict[str, Any] = {}
        if status is not None:
            payload["status"] = status
        if target_agent is not None:
            payload["target_agent"] = target_agent
        if intent is not None:
            payload["intent"] = intent
        if summary is not None:
            payload["summary"] = summary
        if key_points is not None:
            payload["key_points"] = key_points
        if project_applicability is not None:
            payload["project_applicability"] = project_applicability
        if tags is not None:
            payload["tags"] = tags
        if collection is not None:
            payload["collection"] = collection
        if starred is not None:
            payload["starred"] = starred
        if extracted_resources is not None:
            payload["extracted_resources"] = extracted_resources
        if uploader is not None:
            payload["uploader"] = uploader
        if caption is not None:
            payload["caption"] = caption

        client = self._get_client()
        resp = await client.patch(
            f"{self.base_url}/inbox/{safe_id}",
            headers=self._headers(),
            json=payload,
        )
        resp.raise_for_status()
        return dict(resp.json()["item"])

    async def delete_item(self, inbox_id: str) -> bool:
        self._require_configured()
        safe_id = _validate_inbox_id(inbox_id)
        client = self._get_client()
        resp = await client.delete(
            f"{self.base_url}/inbox/{safe_id}",
            headers=self._headers(),
        )
        resp.raise_for_status()
        return bool(resp.json().get("deleted", False))

    async def clear_items(self, *, status: str = "") -> int:
        """Delete all items (or items matching a status) from the personal cloud inbox."""
        self._require_configured()
        params: dict[str, str] = {"confirm": "true"}
        if status and status != "all":
            params["status"] = status.strip().lower()
        client = self._get_client()
        resp = await client.delete(
            f"{self.base_url}/inbox",
            headers=self._headers(),
            params=params,
        )
        resp.raise_for_status()
        return int(resp.json().get("deleted_count", 0))
