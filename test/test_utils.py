"""Validate CLI slugs and directory arguments without running a submission."""
from pathlib import Path
import tempfile
from unittest.mock import patch

import pytest

from runner.utils import directory, slug


@pytest.mark.parametrize("value", ["two-fer", "exercise-2", "two-fer-1"])
def test_valid_slug_is_preserved(value):
    assert slug(value) == value


@pytest.mark.parametrize("value", ["Two-fer", "two_fer", "two fer", "../two-fer", "two-fer!"])
def test_invalid_slug_is_rejected(value):
    with pytest.raises(ValueError):
        slug(value)


def test_existing_directory_is_accepted():
    with tempfile.TemporaryDirectory() as path:
        assert directory(path) == Path(path)


def test_missing_directory_is_rejected():
    with tempfile.TemporaryDirectory() as root:
        with pytest.raises(FileNotFoundError):
            directory(str(Path(root) / "missing"))


def test_regular_file_is_not_accepted_as_a_directory():
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / "file.txt"
        path.write_text("not a directory")
        with pytest.raises(FileNotFoundError):
            directory(str(path))


def test_directory_without_required_access_is_rejected():
    with tempfile.TemporaryDirectory() as path:
        # A Docker root user can bypass mode bits, so control the access result.
        with patch("runner.utils.os.access", return_value=False):
            with pytest.raises(PermissionError):
                directory(path)
