"""
Lint the solution's files with Exercism's Python linter.
"""
from pathlib import Path
from typing import List

from .data import Slug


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
            findings.append({
                "code": finding.id,
                "symbol": finding.symbol,
                "message": finding.message,
                "file": path.name,
                "line": finding.line,
                "column": finding.column,
                "end_line": finding.end_line,
                "end_column": finding.end_column,
            })
    return findings
