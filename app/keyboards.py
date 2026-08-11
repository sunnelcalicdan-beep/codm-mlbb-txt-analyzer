from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def main_keyboard(admin: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("📄 CHECK FILE", callback_data="check"),
            InlineKeyboardButton("⭐ PREMIUM", callback_data="premium"),
        ],
        [
            InlineKeyboardButton("📊 MY STATS", callback_data="stats"),
            InlineKeyboardButton("🧰 TOOLS", callback_data="tools"),
        ],
        [
            InlineKeyboardButton("📋 HISTORY", callback_data="history"),
            InlineKeyboardButton("❓ HELP", callback_data="help"),
        ],
        [InlineKeyboardButton("🎁 REFERRAL", callback_data="referral")],
    ]
    if admin:
        rows.append([InlineKeyboardButton("👑 ADMIN PANEL", callback_data="admin")])
    return InlineKeyboardMarkup(rows)


def back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("‹ MAIN MENU", callback_data="main")]]
    )


def premium_keyboard(referral_url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("⭐ GET PREMIUM", url=referral_url)],
            [InlineKeyboardButton("‹ MAIN MENU", callback_data="main")],
        ]
    )


def admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("👥 USERS", callback_data="admin_users"),
                InlineKeyboardButton("⭐ PREMIUM", callback_data="admin_premium"),
            ],
            [
                InlineKeyboardButton("📊 STATISTICS", callback_data="admin_stats"),
                InlineKeyboardButton("📋 LOGS", callback_data="admin_logs"),
            ],
            [
                InlineKeyboardButton("📢 BROADCAST", callback_data="admin_broadcast"),
                InlineKeyboardButton("🚫 BANS", callback_data="admin_bans"),
            ],
            [
                InlineKeyboardButton("🛠️ MAINTENANCE", callback_data="admin_maintenance"),
                InlineKeyboardButton("⚙️ SETTINGS", callback_data="admin_settings"),
            ],
            [InlineKeyboardButton("‹ MAIN MENU", callback_data="main")],
        ]
    )