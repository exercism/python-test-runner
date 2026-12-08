# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/basic_checker.py and basic_error_checker.py. See NOTICE.

"""Unreachable code, misplaced returns, and jumps out of `finally` clauses."""
import ast

from ..astutils import (
    DEFINITIONS, FUNCTIONS, LOOPS, ancestors, frame_of, holds, in_lambda_body, next_sibling, statement_of,
)
from ..names import assigned_value, qualified_name, refers_to_builtin, single_binding
from ..registry import on

TERMINATING_NAMES = frozenset({"sys.exit", "os._exit", "posix._exit", "nt._exit"})
TERMINATING_BUILTINS = frozenset({"exit", "quit"})
NEVER_RETURNS = frozenset({"typing.NoReturn", "typing_extensions.NoReturn", "typing.Never", "typing_extensions.Never"})


@on(ast.Return, ast.Continue, ast.Break, ast.Raise)
def unreachable(node, module):
    yield from _code_after(node)


@on(ast.Call)
def unreachable_after_exit(node, module):
    if _is_terminating_call(node, module):
        yield from _code_after(statement_of(node))


@on(ast.Return)
def return_outside_function(node, module):
    if not isinstance(frame_of(node), FUNCTIONS):
        yield "return-outside-function", node, None


@on(ast.Return)
def return_in_finally(node, module):
    """Report a return once for each `try` statement whose `finally` clause holds it, however deeply."""
    child = node
    for parent in ancestors(node):
        if isinstance(parent, ast.Try) and holds(parent.finalbody, child):
            yield "return-in-finally", node, None
        child = parent


@on(ast.Return, ast.Break)
def lost_exception(node, module):
    stops = FUNCTIONS if isinstance(node, ast.Return) else LOOPS
    if not any(isinstance(parent, ast.Try) for parent in ancestors(node)):
        return
    child = node
    for parent in ancestors(node):
        if isinstance(parent, stops):
            return
        if holds(getattr(parent, "finalbody", ()), child):
            yield "lost-exception", node, ("return" if isinstance(node, ast.Return) else "break",)
            return
        child = parent


@on(ast.Continue)
def continue_in_finally(node, module):
    for parent in ancestors(node):
        if isinstance(parent, LOOPS) and not holds(parent.orelse, node):
            return
        if isinstance(parent, DEFINITIONS):
            return
        if isinstance(parent, ast.Try) and holds(parent.finalbody, node):
            yield "continue-in-finally", node, None


@on(ast.For, ast.While)
def useless_else_on_loop(node, module):
    if node.orelse and not _loop_exits_early(node):
        yield "useless-else-on-loop", (node.orelse[0].lineno - 1, node), None


def _code_after(statement):
    following = next_sibling(statement)
    if isinstance(following, ast.Expr) and isinstance(following.value, (ast.Yield, ast.YieldFrom)):
        following = next_sibling(following)
    if following is not None:
        yield "unreachable", following, None


def _is_terminating_call(call, module):
    function = call.func
    if not isinstance(function, (ast.Name, ast.Attribute)) or in_lambda_body(call):
        return False
    if isinstance(function, ast.Name) and function.id in TERMINATING_BUILTINS and refers_to_builtin(function, module):
        return True
    if qualified_name(function, module) in TERMINATING_NAMES:
        return True
    if isinstance(function, ast.Name):
        definition = single_binding(function.id, call, module)
        value = assigned_value(definition)
        if value is not None:
            return qualified_name(value, module) in TERMINATING_NAMES
        return _never_returns(definition, call, module)
    return False


def _never_returns(definition, call, module):
    if not isinstance(definition, FUNCTIONS):
        return False
    if isinstance(definition, ast.AsyncFunctionDef) and not isinstance(call.parent, ast.Await):
        return False
    return qualified_name(definition.returns, module) in NEVER_RETURNS


def _loop_exits_early(loop):
    """True if the loop holds a `break` outside its inner loops, as Pylint's useless-else-on-loop check decides.

    Like Pylint there, this also counts a `break` in the loop's own `else`, although it ends an outer loop.
    """
    inner_loops = []
    breaks = []
    stack = list(ast.iter_child_nodes(loop))
    while stack:
        node = stack.pop()
        if isinstance(node, DEFINITIONS):
            continue
        if isinstance(node, LOOPS):
            inner_loops.append(node)
        elif isinstance(node, ast.Break):
            breaks.append(node)
        stack.extend(ast.iter_child_nodes(node))
    return any(not any(_loop_of(item) is inner for inner in inner_loops) for item in breaks)


def _loop_of(node):
    """The loop that a `break` leaves, or None."""
    child, parent = node, node.parent
    while parent is not None and (not isinstance(parent, LOOPS) or holds(parent.orelse, child)):
        child, parent = parent, parent.parent
    return parent
