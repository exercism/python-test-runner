# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""An `else` or `elif` after a block that always returns, raises, breaks or continues."""
import ast

from ..astutils import is_elif
from ..registry import on

EXITS = (
    ("no-else-return", ast.Return),
    ("no-else-raise", ast.Raise),
    ("no-else-break", ast.Break),
    ("no-else-continue", ast.Continue),
)
ELIF_ARGUMENTS = ("elif", 'replace only that "elif" with "if"')
ELSE_ARGUMENTS = ("else", 'remove the "else" and de-indent the code inside it')
# Pylint checks only these two on `try` statements.
TRY_EXITS = EXITS[:2]


@on(ast.If)
def superfluous_else_after_if(node, module):
    if not node.orelse or is_elif(node, module):
        return
    arguments = ELIF_ARGUMENTS if is_elif(node.orelse[0], module) else ELSE_ARGUMENTS
    for symbol, exit_type in EXITS:
        if any(isinstance(statement, exit_type) for statement in node.body):
            yield symbol, node, arguments


@on(ast.Try)
def superfluous_else_after_try(node, module):
    if node.finalbody or not node.orelse:
        return
    for symbol, exit_type in TRY_EXITS:
        if all(any(isinstance(statement, exit_type) for statement in handler.body) for handler in node.handlers):
            yield symbol, node, ELSE_ARGUMENTS
