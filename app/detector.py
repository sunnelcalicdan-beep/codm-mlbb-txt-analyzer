from __future__ import annotations

from .parser import detect_game


def detect_record_game(record: str) -> str:
    return detect_game(record)


def detect_file_game(records: list[str], full_text: str) -> str:
    games = {detect_record_game(record) for record in records} - {"UNKNOWN"}
    if len(games) > 1:
        return "MIXED"
    if games:
        return games.pop()
    return detect_game(full_text)