# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Loops that only yield each item, which `yield from` could replace."""
import ast

from ..astutils import frame_of
from ..registry import on


@on(ast.Yield)
def use_yield_from(node, module):
    statement = node.parent
    loop = statement.parent
    if not (isinstance(node.value, ast.Name) and isinstance(statement, ast.Expr) and isinstance(loop, ast.For)
            and len(loop.body) == 1 and isinstance(loop.target, ast.Name) and loop.target.id == node.value.id):
        return
    if not isinstance(frame_of(node), ast.AsyncFunctionDef):
        yield "use-yield-from", loop, None
