"""Compare reported source with readable expected-text golden files."""
import importlib.util
from pathlib import Path

import pytest

from runner.source import SourceExtractor

EXAMPLES = Path(__file__).with_name("source-examples")


def load_function(source):
    spec = importlib.util.spec_from_file_location(source.stem, source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SourceTest.test_source


@pytest.mark.parametrize("source", sorted(EXAMPLES.glob("*.py")), ids=lambda path: path.stem)
def test_reported_code_matches_source_golden(source):
    reported = SourceExtractor().function_source(load_function(source))
    expected = source.with_suffix(".txt").read_text().rstrip("\n")
    assert reported == expected


def test_same_named_callables_keep_their_own_source_in_one_run():
    extractor = SourceExtractor()
    for name in ["adjacent_methods", "multiline_assertion", "adjacent_methods"]:
        source = EXAMPLES / (name + ".py")
        reported = extractor.function_source(load_function(source))
        assert reported == source.with_suffix(".txt").read_text().rstrip("\n")
