# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Loops that build a string with += where str.join would do."""
import ast

from ..astutils import previous_sibling
from ..registry import on


@on(ast.AugAssign)
def consider_using_join(node, module):
    """Reports `result += item` as the only statement of `for item in items`, after `result = ""`."""
    loop = node.parent
    if not (isinstance(loop, (ast.For, ast.AsyncFor)) and len(loop.body) == 1):
        return
    assign = previous_sibling(loop)
    if not (isinstance(assign, ast.Assign) and isinstance(node.op, ast.Add) and isinstance(node.target, ast.Name)
            and isinstance(loop.target, ast.Name)):
        return
    names = {target.id for target in assign.targets if isinstance(target, ast.Name)}
    if (node.target.id in names and isinstance(assign.value, ast.Constant) and isinstance(assign.value.value, str)
            and name_to_concatenate(node.value) == loop.target.id):
        yield "consider-using-join", node, None


def name_to_concatenate(value):
    """The name added on each pass: `item`, or `f"{item}, "` with one name and any separators around it."""
    if isinstance(value, ast.Name):
        return value.id
    if not isinstance(value, ast.JoinedStr):
        return None
    formatted = [part for part in value.values if isinstance(part, ast.FormattedValue)]
    if len(formatted) == 1 and isinstance(formatted[0].value, ast.Name):
        return formatted[0].value.id
    return None
