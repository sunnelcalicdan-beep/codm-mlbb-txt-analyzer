from __future__ import annotations

import asyncio
import logging
import tempfile
import time
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from telegram import InlineKeyboardMarkup, InputFile, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, TelegramError
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from .admin import dashboard_counts, is_admin
from .config import Settings, ensure_data_directory
from .database import Database
from .exporters import build_exports
from .keyboards import (
    admin_keyboard,
    back_keyboard,
    main_keyboard,
    premium_keyboard,
)
from .models import CheckRecord, User
from .parser import AnalysisResult, analyze_file
from .premium import can_check, consume_check, is_unlimited, max_file_bytes, reset_daily_usage_if_needed
from .queue import ProcessingQueue
from .referrals import parse_referrer, record_referral
from .security import FileValidationError, validate_text_content, validate_txt_file
from .utils import escape, progress_bar, safe_filename

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
# HTTP INFO logs include full request URLs. Telegram bot URLs contain the token,
# so keep those libraries quiet even when application startup is verbose.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("account-analyzer")


class BotRuntime:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.database = Database(settings.database_url)
        self.queue = ProcessingQueue(workers=2)


def _runtime(context: ContextTypes.DEFAULT_TYPE) -> BotRuntime:
    return context.application.bot_data["runtime"]


async def _find_or_create_user(session: AsyncSession, update: Update) -> User:
    telegram_user = update.effective_user
    if telegram_user is None:
        raise RuntimeError("Telegram user is missing")
    user = await session.scalar(
        select(User).where(User.telegram_id == telegram_user.id)
    )
    if user is None:
        user = User(
            telegram_id=telegram_user.id,
            username=telegram_user.username,
            first_name=telegram_user.first_name or "",
        )
        session.add(user)
    else:
        user.username = telegram_user.username
        user.first_name = telegram_user.first_name or ""
    reset_daily_usage_if_needed(user)
    await session.commit()
    return user


async def _get_user(runtime: BotRuntime, update: Update) -> User:
    async with runtime.database.session() as session:
        return await _find_or_create_user(session, update)


async def _maintenance_enabled(runtime: BotRuntime) -> bool:
    return (await runtime.database.get_setting("maintenance", "off")).lower() == "on"


def _is_admin_user(user: User, settings: Settings) -> bool:
    return is_admin(user.telegram_id, settings.admin_id)


def _plan_label(user: User, settings: Settings) -> str:
    if _is_admin_user(user, settings):
        return "👑 ADMIN"
    return "⭐ PREMIUM" if user.premium else "🆓 FREE"


async def _edit(message, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
    try:
        await message.edit_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            logger.debug("Could not edit progress message: %s", exc)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    runtime = _runtime(context)
    user = await _get_user(runtime, update)
    args = context.args or []
    if args:
        async with runtime.database.session() as session:
            current = await session.scalar(
                select(User).where(User.telegram_id == user.telegram_id)
            )
            if current:
                await record_referral(session, current, parse_referrer(args))

    first_name = escape(user.first_name or "there")
    admin = _is_admin_user(user, runtime.settings)
    if admin:
        body = (
            "<b>👑 ADMIN MODE</b>\n\n"
            "<b>✨ FILE ANALYZER</b>\n"
            "Unlimited processing\n"
            "Premium tools unlocked\n"
            "Admin controls available"
        )
    else:
        body = (
            "<b>✨ ACCOUNT FILE ANALYZER</b>\n\n"
            f"Welcome, {first_name}\n\n"
            f"Plan: {_plan_label(user, runtime.settings)}\n\n"
            "📄 Send a <b>.txt</b> file\n"
            "🤖 Game detection is automatic\n"
            "🟢 VALID accounts are exported\n"
            "🔴 INVALID accounts are exported"
        )
    await update.effective_message.reply_text(
        body,
        parse_mode=ParseMode.HTML,
        reply_markup=main_keyboard(admin),
        disable_web_page_preview=True,
    )


async def _guard_user(update: Update, runtime: BotRuntime) -> User | None:
    user = await _get_user(runtime, update)
    if user.banned:
        await update.effective_message.reply_text(
            "🚫 <b>ACCESS RESTRICTED</b>\n\nYour account is currently banned.",
            parse_mode=ParseMode.HTML,
        )
        return None
    if await _maintenance_enabled(runtime) and not _is_admin_user(user, runtime.settings):
        await update.effective_message.reply_text(
            "🛠️ <b>BOT UNDER MAINTENANCE</b>\n\nPlease try again later.",
            parse_mode=ParseMode.HTML,
        )
        return None
    return user


async def _show_plan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    runtime = _runtime(context)
    user = await _get_user(runtime, update)
    limit = "unlimited" if is_unlimited(user, runtime.settings) else (
        runtime.settings.vip_limit if user.premium else runtime.settings.free_limit
    )
    size = runtime.settings.vip_max_mb if user.premium else runtime.settings.free_max_mb
    text = (
        f"<b>{_plan_label(user, runtime.settings)}</b>\n\n"
        "⚡ Priority processing\n"
        f"📦 Up to {size} MB TXT files\n"
        "🧹 Duplicate cleanup\n"
        "📊 Detailed statistics\n"
        "📋 Extended history\n"
        "📦 ZIP exports\n"
        f"♾️ {limit} checks per UTC day"
    )
    await update.effective_message.reply_text(
        text,
        parse_mode=ParseMode.HTML,
        reply_markup=premium_keyboard(runtime.settings.referral_url),
    )


async def _user_stats_text(runtime: BotRuntime, telegram_id: int) -> str:
    async with runtime.database.session() as session:
        user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
        checks = list(
            (
                await session.scalars(
                    select(CheckRecord).where(CheckRecord.telegram_id == telegram_id)
                )
            ).all()
        )
    if user is None:
        return "No stats yet."
    return (
        f"<b>📊 MY STATS</b>\n\n"
        f"Plan: {_plan_label(user, runtime.settings)}\n"
        f"Checks today: {user.checks_today} / "
        f"{'∞' if is_unlimited(user, runtime.settings) else (runtime.settings.vip_limit if user.premium else runtime.settings.free_limit)}\n"
        f"Total checks: {len(checks)}\n"
        f"🟢 Valid parsed: {sum(item.valid for item in checks)}\n"
        f"🔴 Invalid parsed: {sum(item.invalid for item in checks)}"
    )


async def _history_text(runtime: BotRuntime, telegram_id: int) -> str:
    async with runtime.database.session() as session:
        rows = list(
            (
                await session.scalars(
                    select(CheckRecord)
                    .where(CheckRecord.telegram_id == telegram_id)
                    .order_by(CheckRecord.created_at.desc())
                    .limit(10)
                )
            ).all()
        )
    if not rows:
        return "<b>📋 HISTORY</b>\n\nNo checks yet. Send a .txt file to begin."
    lines = ["<b>📋 HISTORY</b>"]
    for index, row in enumerate(rows, start=1):
        lines.append(
            f"\n<b>#{len(rows) - index + 1}</b> · {escape(row.game)}\n"
            f"{row.total} records · {row.valid} valid · {row.invalid} invalid"
        )
    return "\n".join(lines)


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return
    await query.answer()
    runtime = _runtime(context)
    user = await _get_user(runtime, update)
    data = query.data or ""
    admin = _is_admin_user(user, runtime.settings)

    if data == "main":
        await _edit(query.message, "<b>✨ ACCOUNT FILE ANALYZER</b>\n\nChoose an option.", main_keyboard(admin))
    elif data == "check":
        await _edit(
            query.message,
            "<b>📄 CHECK FILE</b>\n\nSend a TXT document and I’ll detect the game, read the existing statuses, remove duplicates, and create the exports.",
            back_keyboard(),
        )
    elif data == "premium":
        await _edit(
            query.message,
            "<b>⭐ PREMIUM</b>\n\nPriority processing, larger files, detailed stats, extended history, and unlimited checks when enabled.",
            premium_keyboard(runtime.settings.referral_url),
        )
    elif data == "stats":
        await _edit(query.message, await _user_stats_text(runtime, user.telegram_id), back_keyboard())
    elif data == "history":
        await _edit(query.message, await _history_text(runtime, user.telegram_id), back_keyboard())
    elif data == "tools":
        await _edit(
            query.message,
            "<b>🧰 TOOLS</b>\n\n"
            "Every tool runs only against the TXT file you upload:\n"
            "🧹 Remove duplicates\n📊 Count records\n🔎 Detect game\n"
            "🟢 Extract valid\n🔴 Extract invalid\n📦 Create ZIP\n📝 Generate summary\n\n"
            "Send a .txt file to run the full toolset.",
            back_keyboard(),
        )
    elif data == "help":
        await _edit(
            query.message,
            "<b>❓ HELP</b>\n\n"
            "1. Send a .txt file.\n"
            "2. The bot detects CODM, MLBB, mixed, or unknown content.\n"
            "3. Statuses are read from the file only; no account login or credential testing occurs.\n"
            "4. Receive valid.txt, invalid.txt, and results.zip.\n\n"
            "Files are processed temporarily and deleted after completion.",
            back_keyboard(),
        )
    elif data == "referral":
        await _edit(
            query.message,
            "<b>🎁 GET PREMIUM</b>\n\n"
            "Use the official referral button below. Opening it is recorded only as a referral event where Telegram provides that information; it does not automatically grant Premium.",
            premium_keyboard(runtime.settings.referral_url),
        )
    elif data == "admin" and admin:
        await _render_admin_message(query.message, runtime)
    elif data.startswith("admin_") and admin:
        await _render_admin_subpage(query.message, runtime, data)


async def _render_admin_message(message, runtime: BotRuntime) -> None:
    async with runtime.database.session() as session:
        counts = await dashboard_counts(session)
    await _edit(
        message,
        "<b>👑 ADMIN PANEL</b>\n\n"
        f"👥 Users: {counts['users']}\n"
        f"⭐ Premium: {counts['premium']}\n"
        f"🚫 Banned: {counts['banned']}\n"
        f"📊 Total Checks: {counts['checks']}\n"
        f"🟢 Valid Parsed: {counts['valid']}\n"
        f"🔴 Invalid Parsed: {counts['invalid']}",
        admin_keyboard(),
    )


async def _render_admin_subpage(message, runtime: BotRuntime, data: str) -> None:
    if data == "admin_users":
        async with runtime.database.session() as session:
            users = list(
                (
                    await session.scalars(
                        select(User).order_by(User.created_at.desc()).limit(20)
                    )
                ).all()
            )
        body = "<b>👥 USERS</b>\n\n" + (
            "\n".join(
                f"{user.telegram_id} · {escape(user.username or user.first_name or 'unknown')} · "
                f"{'PREMIUM' if user.premium else 'FREE'}"
                for user in users
            )
            or "No users yet."
        )
    elif data == "admin_stats":
        async with runtime.database.session() as session:
            counts = await dashboard_counts(session)
        body = (
            "<b>📊 STATISTICS</b>\n\n"
            f"Users: {counts['users']}\nChecks: {counts['checks']}\n"
            f"Valid: {counts['valid']}\nInvalid: {counts['invalid']}"
        )
    elif data == "admin_logs":
        body = await _logs_text(runtime)
    elif data == "admin_premium":
        body = "⭐ Premium management\n\nUse /premium_add USER_ID or /premium_remove USER_ID."
    elif data == "admin_bans":
        body = "🚫 Ban management\n\nUse /ban USER_ID or /unban USER_ID."
    elif data == "admin_broadcast":
        body = "📢 Broadcast\n\nUse /broadcast MESSAGE."
    elif data == "admin_maintenance":
        enabled = await _maintenance_enabled(runtime)
        body = f"🛠️ Maintenance is currently <b>{'ON' if enabled else 'OFF'}</b>.\n\nUse /maintenance on or /maintenance off."
    else:
        body = "⚙️ Settings are controlled by environment variables."
    await _edit(message, body, admin_keyboard())


async def document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    runtime = _runtime(context)
    user = await _guard_user(update, runtime)
    if user is None or update.effective_message is None or update.effective_message.document is None:
        return
    document = update.effective_message.document
    try:
        filename = validate_txt_file(
            document.file_name,
            document.file_size,
            max_file_bytes(user, runtime.settings),
        )
    except FileValidationError as exc:
        await update.effective_message.reply_text(
            f"❌ {escape(exc)}", parse_mode=ParseMode.HTML
        )
        return

    if not can_check(user, runtime.settings):
        await update.effective_message.reply_text(
            "⛔ <b>FREE LIMIT REACHED</b>\n\nUpgrade to Premium for higher limits.",
            parse_mode=ParseMode.HTML,
            reply_markup=premium_keyboard(runtime.settings.referral_url),
        )
        return

    async with runtime.database.session() as session:
        current = await session.scalar(
            select(User).where(User.telegram_id == user.telegram_id)
        )
        if current is None:
            return
        await consume_check(session, current, runtime.settings)

    premium_mode = user.premium or _is_admin_user(user, runtime.settings)
    status_message = await update.effective_message.reply_text(
        "⚡ <b>PREMIUM FAST MODE</b>\n\n" + progress_bar(10)
        if premium_mode
        else "⏳ <b>Processing...</b>\n\n" + progress_bar(10),
        parse_mode=ParseMode.HTML,
    )
    temp_dir = Path(tempfile.mkdtemp(prefix="account-analyzer-"))
    input_path = temp_dir / "upload.txt"
    try:
        telegram_file = await document.get_file()
        await telegram_file.download_to_drive(custom_path=input_path)
        if input_path.stat().st_size > max_file_bytes(user, runtime.settings):
            raise FileValidationError("The TXT file is too large for your plan.")
        text = await asyncio.to_thread(
            input_path.read_text, encoding="utf-8", errors="replace"
        )
        validate_text_content(text)

        async def operation() -> dict[str, object]:
            started = time.perf_counter()
            await _edit(status_message, "📥 <b>READING FILE...</b>\n\n" + progress_bar(25))
            result = await asyncio.to_thread(analyze_file, text)
            await _edit(status_message, "🔎 <b>DETECTING GAME...</b>\n\n" + progress_bar(45))
            await _edit(status_message, "🧠 <b>ANALYZING RECORDS...</b>\n\n" + progress_bar(65))
            await _edit(status_message, "🧹 <b>REMOVING DUPLICATES...</b>\n\n" + progress_bar(80))
            exports = await asyncio.to_thread(build_exports, result, temp_dir)
            elapsed = time.perf_counter() - started
            async with runtime.database.session() as session:
                session.add(
                    CheckRecord(
                        telegram_id=user.telegram_id,
                        filename=safe_filename(filename),
                        game=result.game,
                        total=result.total,
                        valid=result.valid,
                        invalid=result.invalid,
                        duplicates=result.duplicates_removed,
                        processing_time=round(elapsed),
                    )
                )
                await session.commit()
            return {"result": result, "exports": exports, "elapsed": elapsed}

        payload = await runtime.queue.submit(operation, premium=premium_mode)
        result = payload["result"]
        exports = payload["exports"]
        elapsed = payload["elapsed"]
        assert isinstance(result, AnalysisResult)
        await _edit(
            status_message,
            "<b>╭━━━━━━━━━━━━━━━━━━━━╮</b>\n"
            "<b>     ✨ SCAN COMPLETE</b>\n"
            "<b>╰━━━━━━━━━━━━━━━━━━━━╯</b>\n\n"
            f"🎮 Game: <b>{escape(result.game)}</b>\n\n"
            f"📦 Total: {result.total}\n"
            f"🟢 Valid: {result.valid}\n"
            f"🔴 Invalid: {result.invalid}\n"
            f"🧹 Duplicates: {result.duplicates_removed}\n"
            f"⚡ Processing: {'FAST' if premium_mode else 'STANDARD'} ({elapsed:.2f}s)",
        )
        for label in ("valid", "invalid", "zip"):
            await update.effective_message.reply_document(
                document=InputFile(str(exports[label])),
                caption=f"📄 {Path(exports[label]).name}",
            )
    except FileValidationError as exc:
        await _edit(status_message, f"❌ {escape(exc)}")
    except (UnicodeError, OSError, TelegramError) as exc:
        logger.warning("Temporary processing failure for user %s: %s", user.telegram_id, exc)
        await _edit(status_message, "❌ <b>Temporary processing error</b>\n\nPlease try again.")
    except Exception:
        logger.exception("Unexpected processing failure for user %s", user.telegram_id)
        await _edit(status_message, "❌ <b>Could not parse records</b>\n\nPlease check the TXT format and try again.")
    finally:
        for path in temp_dir.glob("*"):
            try:
                path.unlink()
            except OSError:
                pass
        try:
            temp_dir.rmdir()
        except OSError:
            pass


async def _admin_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user = await _get_user(_runtime(context), update)
    if not _is_admin_user(user, _runtime(context).settings):
        await update.effective_message.reply_text("❌ Admin access required.")
        return False
    return True


async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _admin_guard(update, context):
        return
    await _render_admin_message(update.effective_message, _runtime(context))


async def _set_user_field(update: Update, context: ContextTypes.DEFAULT_TYPE, field: str, value: bool) -> None:
    if not await _admin_guard(update, context):
        return
    if not context.args or not context.args[0].isdigit():
        await update.effective_message.reply_text(f"Usage: /{context.args[0] if context.args else field} USER_ID")
        return
    telegram_id = int(context.args[0])
    runtime = _runtime(context)
    async with runtime.database.session() as session:
        user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
        if user is None:
            await update.effective_message.reply_text("User not found.")
            return
        setattr(user, field, value)
        await session.commit()
    label = "Premium" if field == "premium" else "Ban"
    state = "enabled" if value else "removed"
    await update.effective_message.reply_text(f"✅ {label} {state} for {telegram_id}.")


async def premium_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _set_user_field(update, context, "premium", True)


async def premium_remove(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _set_user_field(update, context, "premium", False)


async def ban_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _set_user_field(update, context, "banned", True)


async def unban_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await _set_user_field(update, context, "banned", False)


async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _admin_guard(update, context):
        return
    await _render_admin_subpage(update.effective_message, _runtime(context), "admin_users")


async def userinfo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _admin_guard(update, context):
        return
    if not context.args or not context.args[0].isdigit():
        await update.effective_message.reply_text("Usage: /userinfo USER_ID")
        return
    telegram_id = int(context.args[0])
    runtime = _runtime(context)
    async with runtime.database.session() as session:
        user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
        checks = int(
            (
                await session.scalar(
                    select(func.count(CheckRecord.id)).where(
                        CheckRecord.telegram_id == telegram_id
                    )
                )
            )
            or 0
        )
    if user is None:
        await update.effective_message.reply_text("User not found.")
        return
    await update.effective_message.reply_text(
        f"<b>USER {user.telegram_id}</b>\n"
        f"Name: {escape(user.first_name)}\n"
        f"Username: {escape(user.username or '—')}\n"
        f"Premium: {user.premium}\nBanned: {user.banned}\nChecks: {checks}",
        parse_mode=ParseMode.HTML,
    )


async def _logs_text(runtime: BotRuntime) -> str:
    async with runtime.database.session() as session:
        rows = list(
            (
                await session.scalars(
                    select(CheckRecord).order_by(CheckRecord.created_at.desc()).limit(20)
                )
            ).all()
        )
    if not rows:
        return "<b>📋 LOGS</b>\n\nNo checks recorded."
    lines = ["<b>📋 LOGS</b>"]
    for row in rows:
        lines.append(
            f"\n{row.created_at} · user {row.telegram_id}\n"
            f"{escape(row.filename)} · {escape(row.game)} · "
            f"{row.total} total · {row.valid} valid · {row.invalid} invalid"
        )
    return "\n".join(lines)


async def logs_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _admin_guard(update, context):
        return
    await update.effective_message.reply_text(
        await _logs_text(_runtime(context)),
        parse_mode=ParseMode.HTML,
    )


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _admin_guard(update, context):
        return
    runtime = _runtime(context)
    async with runtime.database.session() as session:
        counts = await dashboard_counts(session)
    await update.effective_message.reply_text(
        "\n".join(f"{key.title()}: {value}" for key, value in counts.items())
    )


async def maintenance_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _admin_guard(update, context):
        return
    if not context.args or context.args[0].lower() not in {"on", "off"}:
        await update.effective_message.reply_text("Usage: /maintenance on|off")
        return
    runtime = _runtime(context)
    await runtime.database.set_setting("maintenance", context.args[0].lower())
    await update.effective_message.reply_text(
        f"🛠️ Maintenance mode {context.args[0].upper()}."
    )


async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await _admin_guard(update, context):
        return
    message = " ".join(context.args).strip()
    if not message:
        await update.effective_message.reply_text("Usage: /broadcast MESSAGE")
        return
    runtime = _runtime(context)
    async with runtime.database.session() as session:
        users = list((await session.scalars(select(User).where(~User.banned))).all())
    sent = 0
    failed = 0
    for user in users:
        try:
            await context.bot.send_message(chat_id=user.telegram_id, text=message)
            sent += 1
        except (Forbidden, TelegramError):
            failed += 1
        await asyncio.sleep(0.05)
    await update.effective_message.reply_text(
        f"📢 <b>Broadcast complete</b>\n\nSent: {sent}\nFailed: {failed}",
        parse_mode=ParseMode.HTML,
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled Telegram update", exc_info=context.error)


async def post_init(application: Application) -> None:
    runtime: BotRuntime = application.bot_data["runtime"]
    ensure_data_directory()
    await runtime.database.init()
    await runtime.queue.start()
    logger.info("BOT STARTED")
    logger.info("ADMIN ID: configured")
    logger.info("DATABASE: connected")
    logger.info("MODE: %s", runtime.settings.environment)


async def post_shutdown(application: Application) -> None:
    runtime: BotRuntime = application.bot_data["runtime"]
    await runtime.queue.stop()
    await runtime.database.close()


def build_application(settings: Settings) -> Application:
    runtime = BotRuntime(settings)
    application: Application = (
        ApplicationBuilder()
        .token(settings.bot_token)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    application.bot_data["runtime"] = runtime
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin_command))
    application.add_handler(CommandHandler("users", users_command))
    application.add_handler(CommandHandler("userinfo", userinfo_command))
    application.add_handler(CommandHandler("premium_add", premium_add))
    application.add_handler(CommandHandler("premium_remove", premium_remove))
    application.add_handler(CommandHandler("ban", ban_user))
    application.add_handler(CommandHandler("unban", unban_user))
    application.add_handler(CommandHandler("broadcast", broadcast_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(CommandHandler("logs", logs_command))
    application.add_handler(CommandHandler("maintenance", maintenance_command))
    application.add_handler(CallbackQueryHandler(callback_router))
    application.add_handler(
        MessageHandler(filters.Document.ALL, document_handler)
    )
    application.add_error_handler(error_handler)
    return application


def main() -> None:
    settings = Settings.from_env()
    application = build_application(settings)
    application.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=False,
    )


if __name__ == "__main__":
    main()