# CODM / MLBB TXT Account File Analyzer

Privacy-safe Telegram bot that analyzes uploaded TXT records, detects the game from file content, separates explicit VALID and INVALID statuses, removes duplicates, and returns text and ZIP exports.

## Run & Operate

- `python -m app.main` — run the Telegram polling worker
- `pytest -q` — run parser, exporter, and security tests
- `pip install -r requirements.txt` — install Python dependencies
- Required secret: `BOT_TOKEN`
- Production database: `DATABASE_URL` pointing to PostgreSQL

## Stack

- Python 3.12, `python-telegram-bot` async polling
- PostgreSQL with SQLAlchemy async; SQLite is the local fallback
- Temporary-file processing with no permanent upload storage
- Render Background Worker via `Dockerfile` and `render.yaml`

## Where things live

- `app/parser.py` — source of truth for splitting, game detection, status detection, deduplication, and analysis
- `app/main.py` — Telegram handlers, queue integration, admin commands, and lifecycle
- `app/models.py` — SQLAlchemy schema
- `app/exporters.py` — valid/invalid/summary/ZIP generation
- `migrations/001_initial.sql` — PostgreSQL schema
- `tests/` — parser, exporter, and upload-security coverage

## Architecture decisions

- Statuses are read only from the supplied text; the bot never contacts game or identity providers.
- Uploaded files are processed in a generated temporary directory and removed after exports are sent.
- Premium jobs use a priority queue so premium work is scheduled before free work.
- The database stores only aggregate results and safe metadata, never raw account records.

## Product

Users send a `.txt` file and receive automatic CODM/MLBB/UNKNOWN or MIXED detection, explicit VALID/INVALID exports, duplicate counts, a summary, daily free limits, premium limits, history, referrals, and ZIP output. Admins have user, plan, ban, maintenance, broadcast, stats, and log controls.

## User preferences

- Keep bot tokens and uploaded account data out of source control and logs.

## Gotchas

- A regenerated `BOT_TOKEN` must be supplied through Replit Secrets or the deployment environment.
- Apply `migrations/001_initial.sql` for a managed PostgreSQL schema when a migration runner is preferred; startup also bootstraps missing tables.
- `VIP_LIMIT=0` means unlimited premium checks.

## Pointers

- See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details
