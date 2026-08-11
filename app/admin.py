from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import CheckRecord, User


def is_admin(telegram_id: int | None, admin_id: int) -> bool:
    return telegram_id is not None and telegram_id == admin_id


async def dashboard_counts(session: AsyncSession) -> dict[str, int]:
    users = int((await session.scalar(select(func.count(User.id)))) or 0)
    premium = int(
        (await session.scalar(select(func.count(User.id)).where(User.premium))) or 0
    )
    banned = int(
        (await session.scalar(select(func.count(User.id)).where(User.banned))) or 0
    )
    checks = int((await session.scalar(select(func.count(CheckRecord.id)))) or 0)
    valid = int((await session.scalar(select(func.sum(CheckRecord.valid)))) or 0)
    invalid = int((await session.scalar(select(func.sum(CheckRecord.invalid)))) or 0)
    return {
        "users": users,
        "premium": premium,
        "banned": banned,
        "checks": checks,
        "valid": valid,
        "invalid": invalid,
    }