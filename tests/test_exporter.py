from pathlib import Path

from app.exporters import build_exports
from app.parser import analyze_file


def test_exporter_writes_expected_files(tmp_path: Path) -> None:
    result = analyze_file(
        "CODM UID: 1\nstatus: valid\n\nCODM UID: 2\nstatus: invalid"
    )
    exports = build_exports(result, tmp_path)
    assert set(exports) == {"valid", "invalid", "summary", "zip"}
    assert "CODM UID: 1" in exports["valid"].read_text()
    assert "CODM UID: 2" in exports["invalid"].read_text()
    assert "GAME: CODM" in exports["summary"].read_text()
    assert {"valid.txt", "invalid.txt", "summary.txt"} == set(
        __import__("zipfile").ZipFile(exports["zip"]).namelist()
    )