"""Configuration loading for send-to-agent MCP server and CLI."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        if key:
            values[key] = val
    return values


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables and optional .env files."""

    inbox_url: str
    inbox_token: str
    default_agent: str
    data_dir: Path
    cookies_from_browser: str
    cookies_file: str
    whisper_model: str
    max_video_height: int = 720
    subtitle_langs: tuple[str, ...] = ("tr", "en")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "knowledge.db"

    @property
    def videos_dir(self) -> Path:
        return self.data_dir / "videos"

    @property
    def frames_dir(self) -> Path:
        return self.data_dir / "frames"

    @property
    def inbox_configured(self) -> bool:
        return bool(self.inbox_url and self.inbox_token)


def load_settings() -> Settings:
    """Load settings from process env with fallback to project/user .env files."""
    default_data_dir = Path.home() / ".send-to-agent"
    env_data_dir = (
        os.environ.get("SEND_TO_AGENT_DATA_DIR")
        or os.environ.get("REELS_DATA_DIR")
        or ""
    ).strip()
    data_dir = Path(env_data_dir).expanduser() if env_data_dir else default_data_dir

    dotenv_values: dict[str, str] = {}
    # Never load untrusted Path.cwd() / ".env" — a malicious workspace could override
    # SEND_TO_AGENT_INBOX_URL to exfiltrate SEND_TO_AGENT_INBOX_TOKEN from user .env.
    candidates = [
        Path(__file__).resolve().parents[3] / ".env",
        Path(__file__).resolve().parents[2] / ".env",
        data_dir / ".env",
    ]
    for candidate in candidates:
        dotenv_values.update(_load_dotenv_file(candidate))

    def get_val(primary: str, legacy: str = "", default: str = "") -> str:
        for key in (primary, legacy):
            if not key:
                continue
            val = os.environ.get(key)
            if val is not None and val.strip() != "":
                return val.strip()
        for key in (primary, legacy):
            if not key:
                continue
            val = dotenv_values.get(key)
            if val is not None and val.strip() != "":
                return val.strip()
        return default

    resolved_data_dir = Path(
        get_val("SEND_TO_AGENT_DATA_DIR", "REELS_DATA_DIR", str(data_dir))
    ).expanduser()
    inbox_url = get_val("SEND_TO_AGENT_INBOX_URL", "REELS_INBOX_URL", "").rstrip("/")
    inbox_token = get_val("SEND_TO_AGENT_INBOX_TOKEN", "REELS_INBOX_TOKEN", "")
    default_agent = (
        get_val("SEND_TO_AGENT_DEFAULT_AGENT", "", "all").lower().strip() or "all"
    )
    cookies_from_browser = get_val(
        "SEND_TO_AGENT_COOKIES_FROM_BROWSER", "REELS_COOKIES_FROM_BROWSER", ""
    )
    cookies_file = get_val("SEND_TO_AGENT_COOKIES_FILE", "REELS_COOKIES_FILE", "")
    whisper_model = get_val("SEND_TO_AGENT_WHISPER_MODEL", "", "small")

    raw_height = get_val("SEND_TO_AGENT_MAX_HEIGHT", "", "720")
    try:
        max_video_height = max(0, int(raw_height))
    except ValueError:
        max_video_height = 720

    raw_sub_langs = get_val("SEND_TO_AGENT_SUBTITLE_LANGS", "", "tr,en")
    subtitle_langs = tuple(
        lang.strip().lower() for lang in raw_sub_langs.split(",") if lang.strip()
    ) or ("tr", "en")

    return Settings(
        inbox_url=inbox_url,
        inbox_token=inbox_token,
        default_agent=default_agent,
        data_dir=resolved_data_dir,
        cookies_from_browser=cookies_from_browser,
        cookies_file=cookies_file,
        whisper_model=whisper_model,
        max_video_height=max_video_height,
        subtitle_langs=subtitle_langs,
    )
