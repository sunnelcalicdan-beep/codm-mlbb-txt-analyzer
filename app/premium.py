from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from .config import Settings
from .models import User


def current_utc_day() -> date:
    return datetime.now(UTC).date()


def reset_daily_usage_if_needed(user: User) -> None:
    today = current_utc_day()
    if user.last_check_day != today:
        user.checks_today = 0
        user.last_check_day = today


def is_unlimited(user: User, settings: Settings) -> bool:
    return user.telegram_id == settings.admin_id or (
        user.premium and settings.vip_limit == 0
    )


def can_check(user: User, settings: Settings) -> bool:
    reset_daily_usage_if_needed(user)
    if is_unlimited(user, settings):
        return True
    limit = settings.vip_limit if user.premium else settings.free_limit
    return user.checks_today < limit


def max_file_bytes(user: User, settings: Settings) -> int:
    return settings.vip_max_bytes if user.premium or user.telegram_id == settings.admin_id else settings.free_max_bytes


async def consume_check(session: AsyncSession, user: User, settings: Settings) -> None:
    reset_daily_usage_if_needed(user)
    user.checks_today += 1
    await session.commit()