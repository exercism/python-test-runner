"""Record final collection order using the real reporter and pytest items."""
import json
from pathlib import Path
import sys

import pytest

from runner import ResultsReporter


class CollectionRecorder:
    @pytest.hookimpl(hookwrapper=True, tryfirst=True)
    def pytest_collection_modifyitems(self, items):
        yield
        Path(sys.argv[1]).write_text(json.dumps([item.name for item in items]))


if __name__ == "__main__":
    raise SystemExit(pytest.main(
        ["--collect-only", "-q", *sys.argv[2:]],
        plugins=[ResultsReporter(), CollectionRecorder()],
    ))
