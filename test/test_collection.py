"""Exercise collection with pytest's real native and doctest items."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

EXAMPLES = Path(__file__).with_name("collection-examples")


@pytest.mark.parametrize("arguments, expected", [
    (["native_cases.py"], [
        "test_z_first[second]", "test_z_first[first]", "test_z_second", "test_a_third",
        "test_z_shared[second]", "test_z_shared[first]",
        "test_a_shared[second]", "test_a_shared[first]",
    ]),
    (["--doctest-modules", "examples.py"], ["examples.z_first", "examples.a_second"]),
    (["examples.txt"], ["examples.txt"]),
], ids=["native-parameters-and-class", "module-doctests", "text-doctest"])
def test_collection_uses_source_locations_without_parsing_test_ids(arguments, expected):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "order.json"
        process = subprocess.run(
            [sys.executable, str(EXAMPLES / "check_collection.py"), str(output), *arguments],
            cwd=EXAMPLES, text=True, capture_output=True,
            env={**os.environ, "PYTHONPATH": str(EXAMPLES.parents[1])},
        )
        assert process.returncode == 0, process.stdout + process.stderr
        assert json.loads(output.read_text()) == expected
