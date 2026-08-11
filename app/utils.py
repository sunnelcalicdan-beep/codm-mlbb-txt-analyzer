from __future__ import annotations

import html
from pathlib import Path


def escape(value: object) -> str:
    return html.escape(str(value), quote=False)


def progress_bar(percent: int, width: int = 10) -> str:
    filled = max(0, min(width, round(percent / 100 * width)))
    return f"[{'█' * filled}{'░' * (width - filled)}] {percent}%"


def safe_filename(filename: str) -> str:
    return Path(filename).name[:255]