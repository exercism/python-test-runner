# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""Where a finding starts and ends, as Pylint reports it."""
import ast
import re

DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
KEYWORDS_AND_NAME = re.compile(r"(?:async\s+def|def|class)\s+\w+")


def span(where, module):
    """Return (line, column, end line, end column) for what a check gives as the place of its finding.

    A node gives the node's own span. A line number, or (line, column), gives no end.
    (line, node) gives the node's columns and end on another line, as when Pylint passes both.
    A tuple of four numbers is used as it is.
    """
    if isinstance(where, int):
        return where, 0, None, None
    if isinstance(where, tuple):
        if len(where) == 4:
            return where
        line, column = where
        if isinstance(column, ast.AST):
            return line, *span(column, module)[1:]
        return line, column, None, None
    if isinstance(where, DEFINITIONS):
        return definition_span(where, module)
    return where.lineno, where.col_offset, where.end_lineno, where.end_col_offset


def definition_span(node, module):
    """Pylint points at the keywords and the name of a function or class: `async def name`."""
    line = module.lines[node.lineno - 1]
    match = KEYWORDS_AND_NAME.match(line, node.col_offset)
    if match:
        return node.lineno, node.col_offset, node.lineno, match.end()
    return node.lineno, node.col_offset, node.end_lineno, node.end_col_offset
