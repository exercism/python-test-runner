# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/extensions/redefined_loop_name.py. See NOTICE.

"""Loop variables that are assigned again inside the loop."""
import ast

from ..astutils import ancestors, scope_of
from ..config import DUMMY_VARIABLES
from ..registry import on

UNPACKING = (ast.Tuple, ast.List, ast.Starred)


@on(ast.Name)
def redefined_loop_name(node, module):
    if isinstance(node.ctx, ast.Store) and is_assignment_target(node):
        loop = outer_loop_binding(node, node.id)
        if loop is not None:
            yield "redefined-loop-name", node, (node.id, loop.lineno)


@on(ast.For)
def redefined_loop_name_by_loop(node, module):
    for name in loop_variables(node):
        loop = outer_loop_binding(node, name)
        if loop is not None:
            yield "redefined-loop-name", node, (name, loop.lineno)


def is_assignment_target(name):
    parent = name.parent
    while isinstance(parent, UNPACKING):
        parent = parent.parent
    return isinstance(parent, ast.AugAssign) or isinstance(parent, ast.Assign) and name is not parent.value


def outer_loop_binding(node, name):
    """The outermost `for` loop around the node, in the same scope, that binds the name. Its `else` doesn't count."""
    scope = scope_of(node)
    found = None
    child = node
    for ancestor in ancestors(node):
        if (isinstance(ancestor, ast.For) and not any(item is child for item in ancestor.orelse)
                and scope_of(ancestor) is scope and name in loop_variables(ancestor)):
            found = ancestor
        child = ancestor
    return found


def loop_variables(loop):
    return [target.id for target in ast.walk(loop.target) if isinstance(target, ast.Name)
            and isinstance(target.ctx, ast.Store) and not DUMMY_VARIABLES.match(target.id)]
