# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""Run every check over one file."""
import warnings

from .finding import Finding
from .messages import MESSAGES
from .module import Module
from .registry import HANDLERS, load_checks

load_checks()


def lint(source, filename="solution.py", strict=False):
    """Return the findings for one file's source, sorted by line.

    A check that raises an exception is skipped. With strict=True the exception is raised.
    """
    # Parsing a student's code can warn about it, for example about an invalid escape in a string.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return _lint(source, filename, strict)


def _lint(source, filename, strict):
    try:
        module = Module(source.removeprefix("\ufeff"), filename)
    except (SyntaxError, ValueError, RecursionError) as error:
        line = getattr(error, "lineno", None) or 1
        return [finding("syntax-error", line, f"Parsing failed: '{error}'")]

    suppressions = module.suppressions
    if suppressions.skip_file:
        return []

    findings = []
    for node_type, checks in HANDLERS.items():
        nodes = module.nodes.get(node_type)
        if not nodes:
            continue
        for check in checks:
            try:
                for node in nodes:
                    for symbol, where, arguments in check(node, module) or ():
                        findings.append(finding(symbol, where, arguments))
            except Exception:
                if strict:
                    raise
    findings = [found for found in findings if not suppressions.suppresses(found)]
    findings += [finding("unknown-option-value", line, (action, name))
                 for line, action, name in suppressions.unknown_options]
    return sorted(findings)


def finding(symbol, where, arguments=None):
    """Build a Finding. `arguments` fills the %s places in the message's text."""
    if isinstance(where, int):
        line, column = where, 0
    elif isinstance(where, tuple):
        line, column = where
    else:
        line, column = where.lineno, where.col_offset
    id, text = MESSAGES[symbol]
    return Finding(line, column, id, symbol, text % arguments if arguments is not None else text)
