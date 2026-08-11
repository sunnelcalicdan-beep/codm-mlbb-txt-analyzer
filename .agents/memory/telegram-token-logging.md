---
name: Telegram token logging
description: Prevent Telegram bot tokens from appearing in HTTP client request logs.
---

Telegram Bot API request URLs contain the bot token, so HTTP client INFO logging must remain disabled or be explicitly redacted in worker logs.

**Why:** A startup smoke test showed that verbose HTTP logging can print the full Bot API URL even when the token is stored securely.

**How to apply:** Keep `httpx` and `httpcore` below INFO in Telegram workers, and treat any token-bearing log output as a credential exposure that requires immediate BotFather rotation.