# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py. See NOTICE.

"""Assigning to a method's self or cls argument."""
import ast

from ..astutils import FUNCTIONS, all_arguments, frame_of, scope_of
from ..names import refers_to_builtin
from ..registry import on


@on(ast.Assign)
def self_cls_assignment(node, module):
    names = set()
    for target in node.targets:
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, ast.Tuple):
            names.update(item.id for item in target.elts if isinstance(item, ast.Name))
    if not names:
        return
    scope = scope_of(node)
    if any(isinstance(statement, ast.Nonlocal) for statement in getattr(scope, "body", ())) and scope.parent:
        scope = scope_of(scope)
    if not isinstance(scope, FUNCTIONS) or not isinstance(frame_of(scope), ast.ClassDef) or _is_static(scope, module):
        return
    arguments = all_arguments(scope)
    if arguments and arguments[0].arg in names:
        yield "self-cls-assignment", node, (arguments[0].arg,)


def _is_static(function, module):
    return any(isinstance(decorator, ast.Name) and decorator.id == "staticmethod"
               and refers_to_builtin(decorator, module) for decorator in function.decorator_list)
