from __future__ import annotations

import zipfile
from pathlib import Path

from .parser import AnalysisResult


def _records_text(records: list[str]) -> str:
    if not records:
        return ""
    return "\n\n".join(records) + "\n"


def build_exports(result: AnalysisResult, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    valid_path = output_dir / "valid.txt"
    invalid_path = output_dir / "invalid.txt"
    summary_path = output_dir / "summary.txt"
    zip_path = output_dir / "results.zip"

    valid_path.write_text(_records_text(result.valid_records), encoding="utf-8")
    invalid_path.write_text(_records_text(result.invalid_records), encoding="utf-8")
    summary_path.write_text(
        "\n".join(
            [
                f"GAME: {result.game}",
                f"TOTAL: {result.total}",
                f"VALID: {result.valid}",
                f"INVALID: {result.invalid}",
                f"UNCLASSIFIED: {result.unknown_status}",
                f"DUPLICATES REMOVED: {result.duplicates_removed}",
                f"PROCESSED: {result.processed_at.isoformat()}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in (valid_path, invalid_path, summary_path):
            archive.write(path, arcname=path.name)
    return {
        "valid": valid_path,
        "invalid": invalid_path,
        "summary": summary_path,
        "zip": zip_path,
    }