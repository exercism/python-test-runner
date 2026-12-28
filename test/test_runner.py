"""
Run tests on the test runner itself.
"""
import json
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
RUNNER = ROOT.joinpath("..", "bin", "run.sh").resolve(strict=True)

TESTS = sorted(ROOT.glob("example*/example*_test.py"))


def run_in_subprocess(test_path, golden_path, args=None):
    """
    Run given tests against the given golden file.
    """
    exercise_dir = test_path.parent
    exercise_name = exercise_dir.name
    args = ["--color=no"] + (args or [])
    with tempfile.TemporaryDirectory(prefix="test-runner-tests", dir=ROOT) as tmp_dir:
        rc = subprocess.run(
            [RUNNER, exercise_name, exercise_dir, tmp_dir] + args, env={}
        ).returncode
        results = Path(tmp_dir).joinpath("results.json").resolve(strict=True)
        return json.loads(results.read_text()), json.loads(golden_path.read_text()), rc


@pytest.fixture(params=TESTS)
def test_with_golden(request):
    """
    Path to a test and its golden file.
    """
    path = request.param
    golden = path.parent.joinpath("results.json").resolve(strict=True)
    return path, golden


def test_results_matches_golden_file(test_with_golden):
    """
    Test that the results of a run matches the golden file.
    """
    results, golden, rc = run_in_subprocess(*test_with_golden)
    assert results == golden, "results must match the golden file"
    assert rc == 0, f"return code must be 0 even when errors occur: got {rc}"


@pytest.mark.parametrize("example", [
    "example-failure-then-success",
    "example-empty-file",
], ids=["test-failure", "collection-error"])

@pytest.mark.parametrize("arguments", [
    ["--tb=long"],
    ["--tb", "long"],
], ids=["equals", "separate"])

def test_traceback_flags_preserve_golden_json(example, arguments):
    """Both traceback flag forms must preserve the complete JSON response."""
    directory = ROOT / example
    test_path = directory / (example.replace("-", "_") + "_test.py")
    results, golden, rc = run_in_subprocess(
        test_path, directory / "results.json", args=arguments,
    )
    assert results == golden, "traceback flags must preserve the complete golden response"
    assert rc == 0, f"return code must be 0 even when errors occur: got {rc}"
