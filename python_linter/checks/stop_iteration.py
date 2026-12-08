# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py and pylint/checkers/utils.py. See NOTICE.

"""Generators that end by raising StopIteration, directly or through `next()`."""
import ast

from ..astutils import FUNCTIONS, enclosing, exception_handlers, frame_of
from ..classes.bases import class_ancestors
from ..module import per_file
from ..names import last_assigned_value, meaning
from ..registry import on

INFINITE_ITERATORS = frozenset({"itertools.count", "itertools.cycle"})
STOP_ITERATION = "builtins.StopIteration"


@on(ast.Raise)
def raise_stop_iteration(node, module):
    if node.exc is None or not is_generator(frame_of(node), module) or ignores_stop_iteration(node, module):
        return
    if is_stop_iteration(node.exc.func if isinstance(node.exc, ast.Call) else node.exc, module):
        yield "stop-iteration-return", node, None


@on(ast.Call)
def next_without_default(node, module):
    if len(node.args) != 1 or not isinstance(node.func, ast.Name):
        return
    if meaning(node.func, module) != "builtins.next":
        return
    frame = enclosing(node, ast.Module, ast.ClassDef, ast.Lambda, *FUNCTIONS)
    if is_generator(frame, module) and not ignores_stop_iteration(node, module) and not is_infinite_iterator(
            node.args[0], module):
        yield "stop-iteration-return", node, None


def is_generator(function, module):
    return isinstance(function, FUNCTIONS) and function in generators(module)


@per_file
def generators(module):
    """The functions that yield."""
    return {enclosing(node, ast.Lambda, *FUNCTIONS) for node in module.of_type(ast.Yield, ast.YieldFrom)}


def is_stop_iteration(node, module):
    resolved = meaning(node, module)
    if isinstance(resolved, ast.ClassDef):
        return STOP_ITERATION in class_ancestors(resolved, module)
    return resolved == STOP_ITERATION


def ignores_stop_iteration(node, module):
    if exception_handlers(node, "StopIteration"):
        return True
    for statement in [ancestor for ancestor in walk_up(node) if isinstance(ancestor, ast.With)]:
        for item in statement.items:
            call = item.context_expr
            if isinstance(call, ast.Call) and meaning(call.func, module) == "contextlib.suppress" and any(
                    suppresses_stop_iteration(argument, module) for argument in call.args):
                return True
    return False


def walk_up(node):
    while node.parent is not None:
        node = node.parent
        yield node


def suppresses_stop_iteration(argument, module):
    if isinstance(argument, ast.Tuple):
        return any(is_named_stop_iteration(element, module) for element in argument.elts)
    return is_named_stop_iteration(argument, module)


def is_named_stop_iteration(node, module):
    resolved = meaning(node, module)
    return resolved == STOP_ITERATION or (isinstance(resolved, ast.ClassDef) and resolved.name == "StopIteration")


def is_infinite_iterator(node, module):
    if isinstance(node, ast.Name):
        node = last_assigned_value(node, module)
    return isinstance(node, ast.Call) and meaning(node.func, module) in INFINITE_ITERATORS
