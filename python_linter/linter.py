# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""Run every check over one file."""
import warnings

from .finding import Finding
from .messages import MESSAGES
from .module import Module
from .positions import span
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
                        findings.append(finding(symbol, where, arguments, module))
            except Exception:
                if strict:
                    raise
    findings = [found for found in findings if not suppressions.suppresses(found)]
    findings += [finding("unknown-option-value", line, (action, name))
                 for line, action, name in suppressions.unknown_options]
    return sorted(findings, key=lambda found: found[:5])


def finding(symbol, where, arguments=None, module=None):
    """Build a Finding. `arguments` fills the %s places in the message's text."""
    id, text = MESSAGES[symbol]
    message = text % arguments if arguments is not None else text
    line, column, end_line, end_column = span(where, module)
    return Finding(line, column, id, symbol, message, end_line, end_column)
