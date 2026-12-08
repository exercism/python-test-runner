# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py. See NOTICE.

"""cell-var-from-loop: a closure that uses a variable of the loop it is defined in."""
import ast

from ...astutils import COMPREHENSIONS, FUNCTIONS
from .defined_before import is_default_argument


def check_late_binding_closure(checker, node):
    """Report a closure's variable that a loop around the closure assigns.

    Closures that are called at once, as in `(lambda: i)()`, or returned from the loop are fine.
    """
    scopes = checker.scopes
    node_scope = scopes.frame(node)
    if is_default_argument(scopes, node, node_scope):
        node_scope = scopes.frame(scopes.parent(node_scope))
    if not isinstance(node_scope, (ast.Lambda, *FUNCTIONS)) or node.id in scopes.locals(node_scope):
        return
    if not checker.in_loop(node_scope):
        return
    assign_scope, bindings = checker.lookup(node)
    if not (bindings and scopes.parent_of(assign_scope, node_scope)):
        return
    if isinstance(assign_scope, COMPREHENSIONS):
        checker.add("cell-var-from-loop", node, node.id)
        return
    maybe_for = bindings[0]
    while maybe_for is not None and not isinstance(maybe_for, (ast.For, ast.AsyncFor)):
        if maybe_for is assign_scope:
            return
        maybe_for = scopes.parent(maybe_for)
    parent = scopes.parent(node_scope)
    if (maybe_for is not None and scopes.parent_of(maybe_for, node_scope)
            and not (isinstance(parent, ast.Call) and parent.func is node_scope)
            and parent is not None and not isinstance(scopes.statement(node_scope), ast.Return)):
        checker.add("cell-var-from-loop", node, node.id)
