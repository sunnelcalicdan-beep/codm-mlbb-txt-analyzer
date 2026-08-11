from app.parser import analyze_file, detect_game, detect_status, remove_duplicates, split_records


def test_detect_game_scores_indicators() -> None:
    assert detect_game("CODM UID: 123\nActivision\nstatus: valid") == "CODM"
    assert detect_game("MLBB\nMoonton\nZone ID: 7\nstatus: valid") == "MLBB"
    assert detect_game("hello world") == "UNKNOWN"


def test_detect_status_invalid_has_priority() -> None:
    assert detect_status("status: invalid; previous result: valid") == "INVALID"
    assert detect_status("account: valid") == "VALID"
    assert detect_status("no status here") == "UNKNOWN"


def test_split_blank_line_records_and_preserves_content() -> None:
    text = "Record 1:\nCODM UID: 1\nstatus: valid\n\nRecord 2:\nCODM UID: 2\nstatus: invalid"
    records = split_records(text)
    assert len(records) == 2
    assert "CODM UID: 1" in records[0]
    assert "status: invalid" in records[1]


def test_split_one_record_per_line() -> None:
    records = split_records("CODM UID 1 - VALID\nCODM UID 2 - INVALID")
    assert records == ["CODM UID 1 - VALID", "CODM UID 2 - INVALID"]


def test_remove_duplicates_keeps_first_record() -> None:
    records, removed = remove_duplicates(["UID: 1\nVALID", " uid: 1  valid ", "UID: 2 INVALID"])
    assert removed == 1
    assert records[0] == "UID: 1\nVALID"


def test_analyze_file_creates_mixed_game_result() -> None:
    text = (
        "CODM UID: 1\nstatus: valid\n\n"
        "MLBB Zone ID: 2\nstatus: invalid\n\n"
        "CODM UID: 1\nstatus: valid"
    )
    result = analyze_file(text)
    assert result.game == "MIXED"
    assert result.total == 2
    assert result.valid == 1
    assert result.invalid == 1
    assert result.duplicates_removed == 1