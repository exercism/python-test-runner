"""Check student-facing syntax diagnostics with ordinary Python file fixtures."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = Path(__file__).with_name("syntax-examples")
INTRO = "Python couldn't read your solution, so the tests haven't run yet."


def run_example(example, checks="checks.py", extra_files=None,
                solution_files=None, metadata=True):
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        solution, output = directory / "solution", directory / "output"
        solution.mkdir()
        output.mkdir()
        shutil.copyfile(EXAMPLES / example, solution / "solution.py")
        test_file = "checks.py" if metadata else "solution_test.py"
        shutil.copyfile(EXAMPLES / checks, solution / test_file)
        for source, target in (extra_files or {}).items():
            destination = solution / target
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(EXAMPLES / source, destination)
        if metadata:
            (solution / ".meta").mkdir()
            config = {"files": {"solution": solution_files or ["solution.py"],
                                "test": [test_file]}}
            (solution / ".meta/config.json").write_text(json.dumps(config))
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1",
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        run = subprocess.run(
            [sys.executable, str(ROOT / "bin/run.py"), "solution", str(solution),
             str(output)], cwd=ROOT, env=env, capture_output=True, text=True,
        )
        assert run.returncode == 0, run.stdout + run.stderr
        return json.loads((output / "results.json").read_text())


@pytest.mark.parametrize("example, error_name, source", [
    ("missing_colon.py", "SyntaxError", "def hello()"),
    ("bad_indentation.py", "IndentationError", 'return "Hello, World!"'),
    ("unclosed_parenthesis.py", "SyntaxError", "return ("),
    ("unicode.py", "SyntaxError", "résultat = )"),
])
def test_solution_syntax_error_has_source_and_caret(example, error_name, source):
    result = run_example(example)
    assert result["status"] == "error"
    assert result["tests"] == []
    message = result["message"]
    assert message.startswith(INTRO)
    assert 'File "solution.py", line ' in message
    assert error_name + ":" in message
    assert source in message
    assert "^" in message
    assert "_pytest" not in message
    assert "/tmp/" not in message
    assert "Traceback" not in message
    if example == "unicode.py":
        lines = message.splitlines()
        index = next(index for index, line in enumerate(lines) if source in line)
        assert lines[index + 1].index("^") == lines[index].index(")")


def test_default_solution_filename_works_without_metadata():
    result = run_example("missing_colon.py", metadata=False)
    assert result["status"] == "error"
    assert result["message"].startswith(INTRO)
    assert 'File "solution.py", line 1' in result["message"]


def test_declared_helper_uses_its_submission_relative_path():
    result = run_example("declared_helper.py", extra_files={
        "missing_colon.py": "helpers/broken.py",
        "package_init.py": "helpers/__init__.py",
    }, solution_files=["solution.py", "helpers/broken.py"])
    assert result["status"] == "error"
    assert result["message"].startswith(INTRO)
    assert 'File "helpers/broken.py", line 1' in result["message"]
    assert "_pytest" not in result["message"]


def test_syntax_error_in_exercise_tests_keeps_existing_reporting():
    result = run_example("valid_solution.py", checks="broken_checks.py")
    assert result["status"] == "error"
    assert INTRO not in result["message"]
    assert "SyntaxError" in result["message"]
    assert "checks.py" in result["message"]


def test_undeclared_test_support_is_not_attributed_to_the_solution():
    result = run_example("valid_solution.py", checks="checks_support.py",
                         extra_files={"missing_colon.py": "test_support.py"})
    assert result["status"] == "error"
    assert INTRO not in result["message"]
    assert "SyntaxError" in result["message"]
    assert "test_support.py" in result["message"]


def test_runtime_syntax_error_remains_a_test_failure():
    result = run_example("runtime_error.py")
    assert result["status"] == "fail"
    assert "message" not in result
    assert len(result["tests"]) == 1
    assert result["tests"][0]["status"] == "fail"
    assert "runtime syntax problem" in result["tests"][0]["message"]
    assert INTRO not in result["tests"][0]["message"]


def test_valid_solution_still_runs_normally():
    result = run_example("valid_solution.py")
    assert result["status"] == "pass"
    assert "message" not in result
    assert len(result["tests"]) == 1
    assert result["tests"][0]["status"] == "pass"


def test_student_defined_exception_keeps_existing_reporting():
    result = run_example("custom_error.py")
    assert result["status"] == "error"
    assert INTRO not in result["message"]
    assert "StudentSyntaxError" in result["message"]
