# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""`super(Class, self)` calls, which Python 3 can write as `super()`."""
import ast

from ..astutils import enclosing
from ..registry import on


@on(ast.Call)
def super_with_arguments(node, module):
    function, arguments = node.func, node.args
    if not (isinstance(function, ast.Name) and function.id == "super" and len(arguments) == 2
            and isinstance(arguments[0], ast.Name) and isinstance(arguments[1], ast.Name)
            and arguments[1].id == "self"):
        return
    class_node = enclosing(node, ast.ClassDef)
    if class_node is not None and arguments[0].id == class_node.name:
        yield "super-with-arguments", node, None
