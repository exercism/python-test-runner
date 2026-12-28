"""Run exercise tests and write their results."""

import json
import shutil
from typing import List

import pytest

from .data import Slug, Directory
from .reporter import ResultsReporter


def _sanitize_args(args: List[str]) -> List[str]:
    clean = []
    skip_next = False
    for arg in args:
        if skip_next:
            skip_next = False
            continue
        if arg == "--tb":
            skip_next = True
            continue
        elif arg.startswith("--tb="):
            continue
        clean.append(arg)
    clean.append("--tb=no")
    return clean


def run(slug: Slug, indir: Directory, outdir: Directory, args: List[str]) -> None:
    """
    Run the tests for the given exercise and produce a results.json.
    """
    test_files = []
    solution_files = [slug.replace("-", "_") + ".py"]
    config_file = indir.joinpath(".meta").joinpath("config.json")

    if config_file.is_file():
        config_data = json.loads(config_file.read_text())
        solution_files = config_data.get("files", {}).get("solution") or solution_files
        for filename in config_data.get('files', {}).get('test', []):
            test_files.append(indir.joinpath(filename))

    if not test_files:
        test_files.append(indir.joinpath(slug.replace("-", "_") + "_test.py"))

    out_file = outdir.joinpath("results.json")

    # run the tests and report
    reporter = ResultsReporter(indir, solution_files)
    pytest.main(_sanitize_args(args or []) + [str(tf) for tf in test_files], plugins=[reporter])

    # dump the report
    out_file.write_text(reporter.results.as_json())

    # remove cache directories
    for cache_dir in ['.pytest_cache', '__pycache__']:
        dirpath = indir / cache_dir
        if dirpath.is_dir() and dirpath.owner() == out_file.owner():
            shutil.rmtree(dirpath)
