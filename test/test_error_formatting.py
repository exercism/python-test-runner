"""Keep helper-level guards for exception graphs and attribution boundaries."""
from pathlib import Path
import tempfile

from runner.errors import format_solution_syntax_error


def test_cyclic_exception_chain_terminates_without_a_false_diagnostic():
    first, second = RuntimeError("first"), RuntimeError("second")
    first.__cause__ = second
    second.__cause__ = first
    with tempfile.TemporaryDirectory() as path:
        assert format_solution_syntax_error(first, Path(path), ["solution.py"]) is None


def test_declared_path_outside_solution_root_is_not_attributed_to_submission():
    with tempfile.TemporaryDirectory() as path:
        root = Path(path) / "solution"
        root.mkdir()
        error = SyntaxError("expected ':'", (str(root.parent / "outside.py"), 1, 12, "def hello()\n"))
        assert format_solution_syntax_error(error, root, ["../outside.py"]) is None
