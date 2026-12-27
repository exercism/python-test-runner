"""Check interactive-input diagnostics using ordinary Python file fixtures."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = Path(__file__).with_name("input-examples")
MESSAGE = (
    "Your code tried to read interactive input, but Exercism's online tests "
    "can't provide that functionality. "
    "The tests pass values to your functions as arguments. "
    "Use those arguments and return the result instead."
)


def run_example(example, checks="checks.py", capture="fd", metadata=True,
                helper=False):
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        solution, output = directory / "solution", directory / "output"
        solution.mkdir()
        output.mkdir()
        shutil.copyfile(EXAMPLES / example, solution / "solution.py")
        test_file = "checks.py" if metadata else "solution_test.py"
        shutil.copyfile(EXAMPLES / checks, solution / test_file)
        solution_files = ["solution.py"]
        if helper:
            shutil.copyfile(EXAMPLES / "function_input.py", solution / "helper.py")
            solution_files.append("helper.py")
        if metadata:
            (solution / ".meta").mkdir()
            (solution / ".meta/config.json").write_text(json.dumps({
                "files": {"solution": solution_files, "test": [test_file]},
            }))
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1",
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        process = subprocess.run(
            [sys.executable, str(ROOT / "bin/run.py"), "solution", str(solution),
             str(output), f"--capture={capture}"], cwd=ROOT, env=env,
            capture_output=True, text=True, timeout=20,
        )
        assert process.returncode == 0, process.stdout + process.stderr
        return json.loads((output / "results.json").read_text())


@pytest.mark.parametrize("capture", ["fd", "sys"])
def test_import_input_has_a_friendly_collection_error(capture):
    result = run_example("import_input.py", capture=capture)
    assert result["status"] == "error"
    assert result["tests"] == []
    assert result["message"] == MESSAGE


@pytest.mark.parametrize("capture", ["fd", "sys"])
def test_function_input_has_a_friendly_test_failure(capture):
    result = run_example("function_input.py", capture=capture)
    assert result["status"] == "fail"
    assert "message" not in result
    assert len(result["tests"]) == 1
    test = result["tests"][0]
    assert test["status"] == "fail"
    assert test["message"] == MESSAGE
    assert test["output"] == "What is your name?"


def test_default_solution_filename_works_without_metadata():
    result = run_example("function_input.py", metadata=False)
    assert result["tests"][0]["message"] == MESSAGE


def test_declared_solution_helper_gets_the_same_diagnostic():
    result = run_example("helper_solution.py", helper=True)
    assert result["tests"][0]["message"] == MESSAGE


def test_unittest_setup_and_teardown_keep_their_failure_status():
    result = run_example("function_input.py", checks="lifecycle_checks.py")
    assert len(result["tests"]) == 2
    assert all(test["status"] == "fail" for test in result["tests"])
    assert all(test["message"] == MESSAGE for test in result["tests"])


def test_pytest_setup_and_teardown_keep_their_error_status():
    result = run_example("function_input.py", checks="fixture_checks.py")
    assert len(result["tests"]) == 2
    assert all(test["status"] == "error" for test in result["tests"])
    assert all(test["message"] == MESSAGE for test in result["tests"])


def test_unittest_and_native_subtests_keep_their_own_diagnostics():
    result = run_example("function_input.py", checks="subtest_checks.py")
    assert result["status"] == "fail"
    failures = [test for test in result["tests"]
                if test["name"].endswith("[variation #1]")]
    assert len(failures) == 2
    assert all(test["status"] == "fail" for test in failures)
    assert all(test["message"] == MESSAGE for test in failures)
    assert all(test["output"] == "What is your name?" for test in failures)
    successes = [test for test in result["tests"]
                 if test["name"].endswith("[variation #2]")]
    assert len(successes) == 2
    assert all(test["status"] == "pass" for test in successes)


def test_unrelated_os_and_eof_errors_keep_existing_messages():
    result = run_example("unrelated_errors.py", checks="error_checks.py")
    assert result["status"] == "fail"
    assert len(result["tests"]) == 2
    assert "OSError: pytest: reading from stdin" in result["tests"][0]["message"]
    assert "EOFError: EOF when reading a file" in result["tests"][1]["message"]
    assert all(test["message"] != MESSAGE for test in result["tests"])


def test_input_in_exercise_tests_is_not_attributed_to_student_code():
    result = run_example("valid_solution.py", checks="exercise_input_checks.py")
    assert result["status"] == "fail"
    assert "OSError: pytest: reading from stdin" in result["tests"][0]["message"]


@pytest.mark.parametrize("example, checks", [
    ("valid_solution.py", "checks.py"),
    ("handled_input.py", "checks.py"),
    ("function_input.py", "provided_input_checks.py"),
])
def test_valid_caught_and_supplied_input_still_work(example, checks):
    result = run_example(example, checks=checks)
    assert result["status"] == "pass"
    assert all(test["status"] == "pass" for test in result["tests"])
