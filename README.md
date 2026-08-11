# CODM / MLBB TXT Account File Analyzer

A privacy-safe Telegram bot for analyzing TXT files that already contain account records. It detects CODM, MLBB, mixed, or unknown content; reads the status already present in each record; removes duplicates; and returns `valid.txt`, `invalid.txt`, and `results.zip`.

## Safety boundary

This bot does **not** log into accounts, test passwords, query game servers, bypass authentication, or verify credentials. It only analyzes the uploaded text. Uploads are stored in a generated temporary directory while processing and are deleted afterward. The database stores aggregate check statistics and safe metadata only; it never stores uploaded record contents.

Regenerate any previously exposed Telegram token in BotFather before putting the new token in the `BOT_TOKEN` secret. Never commit `.env`, tokens, passwords, cookies, session tokens, or API secrets.

## Run locally

1. Install Python 3.12 and the packages:

   ```bash
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env` for local development and set:

   ```dotenv
   BOT_TOKEN=your-regenerated-botfather-token
   DATABASE_URL=sqlite+aiosqlite:///data/bot.db
   ```

   `BOT_TOKEN` should be stored as a Replit Secret in Replit, not pasted into source files.

3. Start the bot:

   ```bash
   python -m app.main
   ```

   If no `DATABASE_URL` is provided, the bot uses `data/bot.db` with SQLite. Production should use PostgreSQL.

4. Run tests:

   ```bash
   pytest -q
   ```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `BOT_TOKEN` | required | BotFather token, supplied securely |
| `ADMIN_ID` | `7842341917` | Telegram ID with admin controls |
| `DATABASE_URL` | local SQLite | PostgreSQL URL in production |
| `FREE_LIMIT` | `5` | Free checks per UTC day |
| `FREE_MAX_MB` | `10` | Free upload size |
| `VIP_MAX_MB` | `50` | Premium upload size |
| `VIP_LIMIT` | `0` | Premium daily limit; `0` means unlimited |
| `REFERRAL_URL` | brief default | Official premium/referral destination |
| `ENVIRONMENT` | `development` | Startup logging mode |

## PostgreSQL

The SQLAlchemy models create missing tables on startup for a simple first boot. The production schema is also available at `migrations/001_initial.sql` and can be applied by a PostgreSQL migration runner before startup. The schema contains:

- `users` — Telegram identity, plan, ban, and daily usage metadata
- `checks` — aggregate check results and safe filename metadata
- `referrals` — referral events without any account records
- `settings` — maintenance mode and future operational settings

## Admin commands

`/admin`, `/users`, `/userinfo USER_ID`, `/premium_add USER_ID`, `/premium_remove USER_ID`, `/ban USER_ID`, `/unban USER_ID`, `/broadcast MESSAGE`, `/stats`, `/logs`, `/maintenance on`, and `/maintenance off`.

Admin logs contain user IDs, usernames, filenames, game classification, counts, processing time, and timestamps. They never include passwords, cookies, session tokens, or uploaded record contents.

## Deployment on Render

This repository includes a Dockerfile and `render.yaml` configured for a Render Background Worker:

1. Push the source to a private repository.
2. Create the Render worker from `render.yaml`.
3. Add `BOT_TOKEN` and `DATABASE_URL` in Render's environment settings.
4. Keep `ADMIN_ID`, limits, and the referral URL aligned with the intended production configuration.

The worker starts with:

```bash
python -m app.main
```

The Telegram polling library handles normal reconnect attempts. A process-level exception handler logs unexpected errors without exposing uploaded content.

## Parser customization

Parser behavior is intentionally isolated in `app/parser.py`:

- `detect_game()` uses scored indicator sets.
- `split_records()` supports blank-line records, account/record headings, UID/player-ID blocks, and one-record-per-line files.
- `detect_status()` gives `INVALID` priority when both status words appear.
- `remove_duplicates()` keeps the first original record.
- `analyze_file()` produces the complete aggregate result.

The parser never authenticates against CODM, MLBB, Garena, Moonton, Facebook, Google, or any other provider.