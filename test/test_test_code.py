"""Compare reported source with readable expected-text golden files."""
from pathlib import Path

import pytest

from runner.data import Hierarchy
from runner.sort import TestOrder as SourceOrder

EXAMPLES = Path(__file__).with_name("source-examples")


@pytest.mark.xfail(strict=True, reason="Known source-boundary bug: extraction truncates the body or includes the next method.")
@pytest.mark.parametrize("source", sorted(EXAMPLES.glob("*.py")), ids=lambda path: path.stem)
def test_reported_code_matches_source_golden(source):
    test_id = Hierarchy(f"{source}::SourceTest::test_source")
    # Collection fills the source cache before the reporter extracts code.
    SourceOrder.lineno(test_id, source)
    reported = SourceOrder.function_source(test_id, source)
    expected = source.with_suffix(".txt").read_text().rstrip("\n")
    assert reported == expected
