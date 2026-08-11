from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime

Game = str
Status = str

CODM_INDICATORS = (
    "codm",
    "call of duty mobile",
    "callofduty",
    "cod mobile",
    "activision",
    "garena",
    "codm uid",
)
MLBB_INDICATORS = (
    "mlbb",
    "mobile legends",
    "mobilelegends",
    "moonton",
    "zone id",
    "server id",
    "ml id",
)


@dataclass(frozen=True)
class AnalysisResult:
    game: Game
    records: list[str]
    valid_records: list[str]
    invalid_records: list[str]
    unknown_status_records: list[str]
    duplicates_removed: int
    processed_at: datetime

    @property
    def total(self) -> int:
        return len(self.records)

    @property
    def valid(self) -> int:
        return len(self.valid_records)

    @property
    def invalid(self) -> int:
        return len(self.invalid_records)

    @property
    def unknown_status(self) -> int:
        return len(self.unknown_status_records)


def _indicator_score(text: str, indicators: tuple[str, ...]) -> int:
    lowered = text.casefold()
    return sum(1 for indicator in indicators if indicator in lowered)


def detect_game(text: str) -> Game:
    """Detect a game from content using multiple indicators, never authentication."""
    codm_score = _indicator_score(text, CODM_INDICATORS)
    mlbb_score = _indicator_score(text, MLBB_INDICATORS)
    if codm_score == 0 and mlbb_score == 0:
        return "UNKNOWN"
    if codm_score == mlbb_score:
        return "UNKNOWN"
    return "CODM" if codm_score > mlbb_score else "MLBB"


def _split_at_line_markers(text: str, pattern: re.Pattern[str]) -> list[str]:
    matches = list(pattern.finditer(text))
    if len(matches) < 2:
        return []
    chunks: list[str] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        chunk = text[match.start() : end].strip("\n")
        if chunk.strip():
            chunks.append(chunk)
    return chunks


def split_records(text: str) -> list[str]:
    """Split common TXT layouts while retaining each record's internal text."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.strip():
        return []

    paragraphs = [
        part.strip("\n")
        for part in re.split(r"\n[ \t]*\n+", normalized)
        if part.strip()
    ]
    if len(paragraphs) > 1:
        return paragraphs

    header_records = _split_at_line_markers(
        normalized,
        re.compile(r"(?im)^[ \t]*(?:account|record)[ \t]+\d+[ \t]*:[ \t]*$"),
    )
    if header_records:
        return header_records

    marker_records = _split_at_line_markers(
        normalized,
        re.compile(r"(?im)^[ \t]*(?:uid|player[ \t]+id)[ \t]*:"),
    )
    if marker_records:
        return marker_records

    lines = normalized.split("\n")
    nonempty_lines = [line for line in lines if line.strip()]
    if len(nonempty_lines) > 1 and len(nonempty_lines) == len(lines):
        return nonempty_lines

    return [normalized.strip("\n")]


def detect_status(record: str) -> Status:
    """Read an explicit status in the record; INVALID always wins ambiguity."""
    if re.search(r"\binvalid\b", record, flags=re.IGNORECASE):
        return "INVALID"
    if re.search(r"\bvalid\b", record, flags=re.IGNORECASE):
        return "VALID"
    return "UNKNOWN"


def _dedupe_key(record: str) -> str:
    return re.sub(r"\s+", " ", record).strip().casefold()


def remove_duplicates(records: list[str]) -> tuple[list[str], int]:
    seen: set[str] = set()
    unique: list[str] = []
    for record in records:
        key = _dedupe_key(record)
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(record)
    return unique, len(records) - len(unique)


def analyze_file(text: str) -> AnalysisResult:
    raw_records = split_records(text)
    records, duplicates_removed = remove_duplicates(raw_records)
    known_games = {detect_game(record) for record in records} - {"UNKNOWN"}
    if len(known_games) > 1:
        game = "MIXED"
    elif known_games:
        game = known_games.pop()
    else:
        game = detect_game(text)

    valid_records: list[str] = []
    invalid_records: list[str] = []
    unknown_status_records: list[str] = []
    for record in records:
        status = detect_status(record)
        if status == "VALID":
            valid_records.append(record)
        elif status == "INVALID":
            invalid_records.append(record)
        else:
            unknown_status_records.append(record)

    return AnalysisResult(
        game=game,
        records=records,
        valid_records=valid_records,
        invalid_records=invalid_records,
        unknown_status_records=unknown_status_records,
        duplicates_removed=duplicates_removed,
        processed_at=datetime.now(UTC),
    )