import pytest

from app.security import FileValidationError, validate_txt_file, validate_text_content


def test_only_txt_is_accepted() -> None:
    assert validate_txt_file("../../safe.txt", 10, 100) == "safe.txt"
    with pytest.raises(FileValidationError):
        validate_txt_file("accounts.csv", 10, 100)


def test_size_and_empty_content_are_rejected() -> None:
    with pytest.raises(FileValidationError):
        validate_txt_file("accounts.txt", 101, 100)
    with pytest.raises(FileValidationError):
        validate_text_content("   ")