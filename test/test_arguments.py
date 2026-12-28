"""Keep runner-owned traceback settings separate from forwarded pytest options."""
import pytest

from runner import _sanitize_args


@pytest.mark.parametrize("arguments, expected", [
    ([], ["--tb=no"]),
    (["--tb=long"], ["--tb=no"]),
    (["--tb", "long"], ["--tb=no"]),
    (
        ["-x", "--tb=long", "-q", "--tb", "native", "--capture=sys"],
        ["-x", "-q", "--capture=sys", "--tb=no"],
    ),
], ids=["default", "equals", "separate", "repeated-flags-with-other-options"])
def test_traceback_options_are_replaced_without_changing_other_arguments(arguments, expected):
    original = arguments.copy()
    assert _sanitize_args(arguments) == expected
    assert arguments == original
