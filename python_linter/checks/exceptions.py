# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/exceptions.py. See NOTICE.

"""Bare excepts, handlers that only re-raise, and raises in handlers that drop the cause."""
import ast
import builtins

from ..astutils import SCOPES, source
from ..classes.bases import lineage
from ..names import refers_to_builtin, resolve
from ..registry import on

TRY_NODES = (ast.Try, ast.TryStar)


@on(*TRY_NODES)
def bare_except(node, module):
    for handler in node.handlers:
        if handler.type is None and not raises(handler.body):
            yield "bare-except", handler, None


@on(*TRY_NODES)
def try_except_raise(node, module):
    """Report a handler that starts with a bare `raise`, unless a later handler catches one of its parents."""
    bare_raise = None
    caught_by_bare_raise = []
    for handler in node.handlers:
        if bare_raise is not None:
            current = handled_exceptions(handler, module)
            if not current or caught_by_bare_raise is None:
                return
            if any(is_subclass(caught, parent, module) is not False
                   for parent in current for caught in caught_by_bare_raise):
                bare_raise = None
        first = handler.body[0]
        if isinstance(first, ast.Raise) and first.exc is None:
            bare_raise = handler
            caught_by_bare_raise = handled_exceptions(handler, module)
    if bare_raise is not None:
        yield "try-except-raise", bare_raise, None


@on(ast.Raise)
def raise_missing_from(node, module):
    if node.exc is None or node.cause is not None:
        return
    handler = enclosing_handler(node)
    if handler is None:
        return
    if handler.name is None:
        caught = "Exception"
        if isinstance(handler.type, (ast.Name, ast.Tuple)):
            caught = source(handler.type)
        yield "raise-missing-from", node, (f"'except {caught} as exc' and ", source(node), "exc")
    elif ((isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name))
          or (isinstance(node.exc, ast.Name) and node.exc.id != handler.name)):
        yield "raise-missing-from", node, ("", source(node), handler.name)


def raises(body):
    return any(isinstance(statement, ast.Raise) for statement in body)


def enclosing_handler(node):
    """The except handler that the node is in, without leaving its function or class."""
    node = node.parent
    while node is not None and not isinstance(node, SCOPES):
        if isinstance(node, ast.ExceptHandler):
            return node
        node = node.parent
    return None


def handled_exceptions(handler, module):
    """The exception classes caught by a handler, [] for a bare except, or None if some are unknown."""
    if handler.type is None:
        return []
    names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    classes = [exception_class(name, module) for name in names]
    return None if None in classes else classes


def exception_class(expr, module):
    """The exception class that a name refers to: a builtin exception, a class from this file, or None."""
    if not isinstance(expr, ast.Name):
        return None
    if refers_to_builtin(expr, module):
        kind = getattr(builtins, expr.id)
        return kind if isinstance(kind, type) and issubclass(kind, BaseException) else None
    found = resolve(expr, module)
    return found if isinstance(found, ast.ClassDef) else None


def is_subclass(child, parent, module):
    """True if the child class strictly inherits from the parent, False if not, None if a base is unknown."""
    if isinstance(child, type):
        return isinstance(parent, type) and child is not parent and issubclass(child, parent)
    classes = lineage(child, module)
    if classes is None:
        return None
    return any(klass is parent or (isinstance(klass, type) and isinstance(parent, type) and issubclass(klass, parent))
               for klass in classes[1:])
