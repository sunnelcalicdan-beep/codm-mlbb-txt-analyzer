from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name, str(default)).strip()
    try:
        return int(value)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_id: int
    database_url: str
    free_limit: int
    free_max_mb: int
    vip_max_mb: int
    vip_limit: int
    referral_url: str
    environment: str

    @property
    def free_max_bytes(self) -> int:
        return self.free_max_mb * 1024 * 1024

    @property
    def vip_max_bytes(self) -> int:
        return self.vip_max_mb * 1024 * 1024

    @classmethod
    def from_env(cls) -> "Settings":
        bot_token = os.getenv("BOT_TOKEN", "").strip()
        if not bot_token:
            raise RuntimeError(
                "BOT_TOKEN is required. Add the regenerated BotFather token as a secret."
            )

        return cls(
            bot_token=bot_token,
            admin_id=_int_env("ADMIN_ID", 7842341917),
            database_url=os.getenv("DATABASE_URL", "sqlite+aiosqlite:///data/bot.db"),
            free_limit=_int_env("FREE_LIMIT", 5),
            free_max_mb=_int_env("FREE_MAX_MB", 10),
            vip_max_mb=_int_env("VIP_MAX_MB", 50),
            vip_limit=_int_env("VIP_LIMIT", 0),
            referral_url=os.getenv(
                "REFERRAL_URL",
                "https://t.me/CatAcccountGeneratorBot?start=ref_7842341917",
            ).strip(),
            environment=os.getenv("ENVIRONMENT", "development").strip().lower(),
        )


def ensure_data_directory() -> None:
    Path("data").mkdir(parents=True, exist_ok=True)