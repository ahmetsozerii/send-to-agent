"""Async HTTP client for the personal Cloudflare Workers Inbox API."""

from __future__ import annotations

from typing import Any

import httpx


class InboxNotConfiguredError(RuntimeError):
    """Raised when SEND_TO_AGENT_INBOX_URL or SEND_TO_AGENT_INBOX_TOKEN is missing."""


class InboxClient:
    """Client for the user's personal send-to-agent Cloudflare Worker."""

    def __init__(self, base_url: str, token: str, *, timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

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
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(f"{self.base_url}/health")
            resp.raise_for_status()
            return dict(resp.json())

    async def list_items(
        self,
        *,
        status: str = "unread",
        agent: str = "all",
        agent_exact: bool = False,
        platform: str = "all",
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

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/inbox",
                headers=self._headers(),
                params=params,
            )
            resp.raise_for_status()
            return list(resp.json().get("items", []))

    async def get_item(self, inbox_id: str) -> dict[str, Any]:
        self._require_configured()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/inbox/{inbox_id}",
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
        source: str = "mcp",
    ) -> dict[str, Any]:
        self._require_configured()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/inbox",
                headers=self._headers(),
                json={
                    "url": url,
                    "note": note,
                    "target_agent": target_agent,
                    "intent": intent,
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
        tags: str | None = None,
        uploader: str | None = None,
        caption: str | None = None,
    ) -> dict[str, Any]:
        self._require_configured()
        payload: dict[str, Any] = {}
        if status is not None:
            payload["status"] = status
        if target_agent is not None:
            payload["target_agent"] = target_agent
        if intent is not None:
            payload["intent"] = intent
        if summary is not None:
            payload["summary"] = summary
        if tags is not None:
            payload["tags"] = tags
        if uploader is not None:
            payload["uploader"] = uploader
        if caption is not None:
            payload["caption"] = caption

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.patch(
                f"{self.base_url}/inbox/{inbox_id}",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            return dict(resp.json()["item"])

    async def delete_item(self, inbox_id: str) -> bool:
        self._require_configured()
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.delete(
                f"{self.base_url}/inbox/{inbox_id}",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return bool(resp.json().get("deleted", False))
