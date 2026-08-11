from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Referral, User


def parse_referrer(args: list[str]) -> int | None:
    if not args:
        return None
    match = re.fullmatch(r"ref_(\d+)", args[0].strip())
    return int(match.group(1)) if match else None


async def record_referral(
    session: AsyncSession, referred_user: User, referrer_id: int | None
) -> bool:
    if not referrer_id or referrer_id == referred_user.telegram_id:
        return False
    if referred_user.referral_used:
        return False
    existing = await session.scalar(
        select(Referral).where(Referral.referred_id == referred_user.telegram_id)
    )
    if existing:
        referred_user.referral_used = True
        return False
    session.add(
        Referral(
            referrer_id=referrer_id,
            referred_id=referred_user.telegram_id,
            status="used",
        )
    )
    referred_user.referral_used = True
    await session.commit()
    return True