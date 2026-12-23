"""Regression checks for stdout ownership, independent of traceback formatting."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = Path(__file__).with_name("stdout-examples")


def run_example(example, *args):
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        solution, output = directory / "solution", directory / "output"
        solution.mkdir()
        output.mkdir()
        shutil.copyfile(EXAMPLES / example, solution / "capture_test.py")
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1",
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        process = subprocess.run(
            [sys.executable, str(ROOT / "bin/run.py"), "capture", str(solution),
             str(output), *args], cwd=ROOT, env=env, text=True, capture_output=True,
        )
        assert process.returncode == 0, process.stdout + process.stderr
        return json.loads((output / "results.json").read_text())


def outputs(result):
    return {test["name"].removeprefix("Capture > "): test.get("output")
            for test in result["tests"]}


@pytest.mark.parametrize("capture", ["fd", "sys"])
@pytest.mark.parametrize("fails", [False, True])
def test_ordinary_unittest_output(capture, fails):
    result = run_example("plain_fail.py" if fails else "plain_pass.py", f"--capture={capture}")
    assert outputs(result) == {"plain": "unmodified\nu\n[variation #1]: student text"}
    assert result["status"] == ("fail" if fails else "pass")


@pytest.mark.parametrize("capture", ["fd", "sys"])
def test_subtest_output_stays_with_its_scope(capture):
    result = run_example("subtest_scopes.py", f"--capture={capture}")
    assert outputs(result) == {
        "scopes [variation #1]": "passing", "scopes [variation #2]": None,
        "scopes [variation #3]": "user text\nu\n[variation #2]: still student text",
        "scopes [variation #4]": "last", "scopes~": "before\nbetween\nafter",
    }
    assert result["status"] == "fail"
    assert all(test["task_id"] == 2 for test in result["tests"])


@pytest.mark.parametrize("fails", [False, True])
def test_nested_subtests_do_not_steal_output(fails):
    result = run_example("nested_fail.py" if fails else "nested_pass.py")
    expected = {"nested [variation #2]": "inner"}
    if fails:
        expected["nested"] = "outer before\nouter after\nparent"
    else:
        expected.update({"nested [variation #1]": "outer before\nouter after",
                         "nested": "parent"})
    assert outputs(result) == expected
    assert result["status"] == ("fail" if fails else "pass")


def test_output_after_subtests_survives_a_parent_failure():
    result = run_example("parent_failure.py")
    assert outputs(result) == {"after [variation #1]": "child", "after": "after child"}
    assert result["status"] == "fail"


def test_truncation_is_independent_for_each_subtest():
    result = run_example("truncation.py")
    captured = outputs(result)
    for variant in (1, 2):
        output = captured[f"truncation [variation #{variant}]"]
        assert len(output) == 500
        assert output.startswith(str(variant) * 20)
        assert output.endswith(" [Output was truncated. Please limit to 500 chars]")
    assert captured["truncation"] is None


def test_native_pytest_subtests_keep_their_capture():
    result = run_example("native_subtests.py")
    captured = {test["name"]: test.get("output") for test in result["tests"]}
    assert captured == {"test native [variation #1]": "native child",
                        "test native": "parent\nafter"}


def test_meltdown_output_is_attached_to_the_actual_variation():
    exercise = ROOT / "test/example-partial-failure-with-subtests-and-stdout"
    with tempfile.TemporaryDirectory() as output:
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1",
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        subprocess.run([sys.executable, str(ROOT / "bin/run.py"), exercise.name,
                        str(exercise), output], cwd=ROOT, env=env,
                       capture_output=True, text=True, check=True)
        results = json.loads((Path(output) / "results.json").read_text())
    efficiency = {test["name"].split(" [variation #")[-1].rstrip("]"): test.get("output")
                  for test in results["tests"]
                  if "reactor efficiency" in test["name"] and "[variation #" in test["name"]}
    assert efficiency == {str(index): "orange" if index in (6, 7, 8, 9) else
                          "black" if index in (11, 12, 13) else None
                          for index in range(1, 14)}
    for test in results["tests"]:
        if "[variation #" not in test["name"]:
            assert "output" not in test


def test_session_cleanup_restores_subtest_and_preserves_stderr():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "cleanup_test.py"
        shutil.copyfile(EXAMPLES / "cleanup_case.py", path)
        env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONDONTWRITEBYTECODE="1",
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
        result = subprocess.run(
            [sys.executable, str(EXAMPLES / "check_session_cleanup.py"), str(path)],
            cwd=ROOT, env=env, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stdout + result.stderr


def test_subtest_exception_does_not_leak_output_into_later_tests():
    result = run_example("subtest_exception.py")
    assert outputs(result) == {
        "first [variation #1]": "before exception",
        "first [variation #2]": "after exception",
        "first": "first parent before\nfirst parent after",
        "second [variation #1]": "second child",
        "second": "second parent",
    }
    failed = next(test for test in result["tests"]
                  if test["name"].endswith("first [variation #1]"))
    assert "RuntimeError: student code crashed" in failed["message"]
    assert result["status"] == "fail"


@pytest.mark.parametrize("failure_phase", [None, "setup", "teardown"])
def test_lifecycle_output_stays_on_its_parent(failure_phase):
    examples = {
        None: "lifecycle_pass.py",
        "setup": "lifecycle_setup_failure.py",
        "teardown": "lifecycle_teardown_failure.py",
    }
    result = run_example(examples[failure_phase])
    expected = {
        "second": "setup test_second\nsecond parent\nteardown test_second",
        "second [variation #1]": "second child",
    }
    if failure_phase == "setup":
        expected["first"] = "setup test_first"
    else:
        expected.update({
            "first": "setup test_first\nfirst parent\nteardown test_first",
            "first [variation #1]": "first child",
        })
    assert outputs(result) == expected
    assert result["status"] == ("pass" if failure_phase is None else "fail")
