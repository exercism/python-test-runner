"""
Lint the solution's files with Exercism's Python linter.
"""
from pathlib import Path
from typing import List

from .data import Slug

# Pylint's documentation groups its pages by the first letter of each check's ID.
DOCS_CATEGORIES = {
    "C": "convention",
    "R": "refactor",
    "W": "warning",
    "E": "error",
    "F": "fatal",
    "I": "information",
}
DOCS_URL = "https://pylint.readthedocs.io/en/stable/user_guide/messages/{category}/{symbol}.html"


def solution_files(slug: Slug, indir: Path, config_data: dict) -> List[Path]:
    """
    The solution files named in .meta/config.json, or SLUG.py when it names none.
    """
    names = config_data.get('files', {}).get('solution', [])
    if not names:
        names = [slug.replace("-", "_") + ".py"]
    return [indir.joinpath(name) for name in names if name.endswith(".py")]


def lint(files: List[Path]) -> List[dict]:
    """
    Return the linter's findings for each file that exists.

    A file that doesn't parse gets no findings, because pytest already reports the syntax error.
    """
    # Imported here so the linter is loaded after the tests have run.
    import python_linter

    findings = []
    for path in files:
        if not path.is_file():
            continue
        source = path.read_bytes().decode("utf-8", errors="replace")
        for finding in python_linter.lint(source, path.name):
            if finding.symbol == "syntax-error":
                continue
            findings.append(_lint_json(finding, path.name))
    return findings


def _lint_json(finding, filename: str) -> dict:
    """
    The finding in the shape of the test runner interface's lints.

    The linter counts columns from 0, as Pylint does, and the interface counts them from 1.
    A finding about a whole line or file has no end.
    """
    lint = {
        "message": finding.message,
        "file": filename,
        "start_line": finding.line,
        "start_column": finding.column + 1,
    }
    if finding.end_line is not None and finding.end_column is not None:
        lint["end_line"] = finding.end_line
        lint["end_column"] = finding.end_column + 1
    lint["rule"] = finding.id
    category = DOCS_CATEGORIES.get(finding.id[:1])
    if category:
        lint["url"] = DOCS_URL.format(category=category, symbol=finding.symbol)
    return lint
