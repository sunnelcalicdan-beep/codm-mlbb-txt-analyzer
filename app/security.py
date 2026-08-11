from __future__ import annotations

from pathlib import Path


class FileValidationError(ValueError):
    pass


def validate_txt_file(filename: str | None, size: int | None, max_bytes: int) -> str:
    safe_name = Path(filename or "").name
    if not safe_name or Path(safe_name).suffix.casefold() != ".txt":
        raise FileValidationError("Only .txt files are supported.")
    if size is not None and size > max_bytes:
        raise FileValidationError("The TXT file is too large for your plan.")
    return safe_name


def validate_text_content(content: str) -> None:
    if not content.strip():
        raise FileValidationError("The TXT file is empty.")
    if "\x00" in content:
        raise FileValidationError("The TXT file contains unsupported binary data.")