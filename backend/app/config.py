"""Runtime settings, read from environment variables.

Every setting has a safe default, so the service starts with no .env file
and no secret keys. Voice input is Wispr Flow on the phone (no server-side
speech-to-text). The optional translation provider switches on only when
its key is present.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from zoneinfo import ZoneInfo


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _real_key(value: str) -> str:
    """Treat the .env.example placeholder as 'no key'."""
    return "" if "your-key" in value.lower() else value


@dataclass(frozen=True)
class Settings:
    data_dir: str
    irad_base_url: str
    translate_provider: str
    openai_api_key: str
    openai_base_url: str
    openai_translate_model: str
    state_code: str
    timezone: str
    far_deadline_hours: int

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def translate_active(self) -> bool:
        return self.translate_provider == "openai" and bool(self.openai_api_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        data_dir=_env("DATA_DIR", "./data"),
        irad_base_url=_env("IRAD_BASE_URL", "http://localhost:8001"),
        translate_provider=_env("TRANSLATE_PROVIDER", "none").lower(),
        openai_api_key=_real_key(_env("OPENAI_API_KEY", "")),
        openai_base_url=_env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        openai_translate_model=_env("OPENAI_TRANSLATE_MODEL", "gpt-4o-mini"),
        state_code=_env("STATE_CODE", "MP").upper(),
        timezone=_env("APP_TIMEZONE", "Asia/Kolkata"),
        far_deadline_hours=int(_env("FAR_DEADLINE_HOURS", "48")),
    )
