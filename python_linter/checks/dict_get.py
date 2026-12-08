# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""`if key in d: x = d[key]` blocks, which `dict.get` could replace."""
import ast

from ..names import scope_bindings
from ..registry import on


@on(ast.If)
def consider_using_get(node, module):
    test, body = node.test, node.body
    if not (isinstance(test, ast.Compare) and len(body) == 1 and isinstance(body[0], ast.Assign)):
        return
    assignment = body[0]
    if not (len(assignment.targets) == 1 and isinstance(assignment.targets[0], ast.Name)
            and isinstance(assignment.value, ast.Subscript)):
        return
    container = test.comparators[0]
    if not (same_name(assignment.value.value, container) and same_name(assignment.value.slice, test.left)
            and is_dict(container, module)):
        return
    other = node.orelse
    if not other or (len(other) == 1 and isinstance(other[0], ast.Assign) and len(other[0].targets) == 1
                     and same_name(assignment.targets[0], other[0].targets[0])):
        yield "consider-using-get", node, None


def same_name(first, second):
    if isinstance(first, ast.Name) and isinstance(second, ast.Name):
        return first.id == second.id and isinstance(first.ctx, ast.Load) == isinstance(second.ctx, ast.Load)
    if isinstance(first, ast.Constant) and isinstance(second, ast.Constant):
        return first.value == second.value
    return False


def is_dict(node, module):
    """True for a dictionary display, or a name that every binding in its scope gives a dictionary."""
    if isinstance(node, ast.Dict):
        return True
    found = scope_bindings(node.id, node, module) if isinstance(node, ast.Name) else None
    return bool(found) and all(gives_dict(binding) for binding in found)


def gives_dict(binding):
    """True for `name = {...}`, and for `**kwargs`, which astroid takes as a dictionary."""
    if isinstance(binding, ast.arg):
        return binding is binding.parent.kwarg
    return (isinstance(binding, ast.Name) and isinstance(binding.parent, ast.Assign)
            and isinstance(binding.parent.value, ast.Dict) and binding in binding.parent.targets)
