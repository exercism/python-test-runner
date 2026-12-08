# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Adapted from astroid's filter_statements.py, nodes/scoped_nodes/ and nodes/node_classes.py
# (LGPL-2.1-or-later, https://github.com/pylint-dev/astroid). See NOTICE.

"""astroid's name lookup: which bindings a name can refer to from where it is used."""
import ast

from .astutils import BUILTIN_NAMES, FUNCTIONS, ancestors
from .scopes import MODULE_SCOPE_ATTRS, is_decorator

BUILTINS = ast.Module(body=[], type_ignores=[])
# Stands for a builtin's definition, or for a module attribute such as __name__.
BUILTIN_BINDING = ast.Pass()
OPTIONAL_ASSIGNS = (ast.For, ast.AsyncFor, ast.comprehension, ast.NamedExpr)
FILTER_BASE = (ast.Import, ast.ImportFrom, ast.Lambda, *FUNCTIONS, ast.ClassDef)


def lookup(scopes, node, name):
    """The scope where `name` is found from `node`, and the bindings that can reach `node`."""
    return scope_lookup(scopes, scopes.scope(node), node, name)


def scope_lookup(scopes, scope, node, name, offset=0):
    if isinstance(scope, ast.Module):
        if name in MODULE_SCOPE_ATTRS and name not in scopes.locals(scope):
            return scope, [BUILTIN_BINDING]
        return _scope_lookup(scopes, scope, node, name, offset)
    frame = scope
    if isinstance(scope, (*FUNCTIONS, ast.Lambda)):
        if name == "__class__" and isinstance(scope, FUNCTIONS):
            outer = scopes.frame(scopes.parent(scope))
            if isinstance(outer, ast.ClassDef):
                return scope, [outer]
        if is_default(node, scope):
            frame, offset = scopes.frame(scopes.parent(scope)), -1
    elif isinstance(scope, ast.ClassDef):
        parent = scopes.parent(node)
        in_decorator = isinstance(parent, (*FUNCTIONS, ast.ClassDef)) and is_decorator(node, parent)
        in_bases = any(node is base or (not scope.type_params and scopes.parent_of(base, node))
                       for base in scope.bases)
        if in_bases or (in_decorator and name in BUILTIN_NAMES):
            frame, offset = scopes.frame(scopes.parent(scope)), -1
    return _scope_lookup(scopes, frame, node, name, offset)


def is_default(node, function):
    arguments = function.args
    return any(node is default for default in arguments.defaults) or any(
        node is default for default in arguments.kw_defaults if default is not None)


def _scope_lookup(scopes, scope, node, name, offset):
    bindings = scopes.locals(scope).get(name)
    found = filter_statements(scopes, node, bindings, scope, offset) if bindings else []
    if found:
        return scope, found
    outer = scopes.parent(scope)
    while outer is not None:
        outer = scopes.scope(outer)
        if not isinstance(outer, ast.ClassDef):
            return scope_lookup(scopes, outer, node, name)
        outer = scopes.parent(outer)
    return BUILTINS, [BUILTIN_BINDING] if name in BUILTIN_NAMES else []


def filter_statements(scopes, base, bindings, frame, offset):
    """astroid's _filter_stmts: drop the bindings that `base` can't see, such as later or overwritten ones."""
    parent = scopes.parent
    if offset == -1:
        myframe = scopes.frame(parent(scopes.frame(base)))
    else:
        myframe = scopes.frame(base)
        if parent(base) is not None and scopes.statement(base) is myframe and parent(myframe) is not None:
            myframe = scopes.frame(parent(myframe))
    mystmt = scopes.statement(base) if parent(base) is not None else None
    mylineno = scopes.fromlineno(mystmt) + offset if myframe is frame and mystmt is not None else 0

    statements = [(node, scopes.statement(node)) for node in bindings]
    if len(statements) > 1 and all(isinstance(stmt, ast.ExceptHandler) for _, stmt in statements):
        statements = [(node, stmt) for node, stmt in statements if scopes.parent_of(stmt, base)]
    found, found_parents = [], []
    for node, stmt in statements:
        line = scopes.fromlineno(stmt)
        if line and line > mylineno > 0:
            break
        if mystmt is stmt and in_decorator(base):
            continue
        if isinstance(node, ast.ClassDef) and any(base is class_base for class_base in node.bases):
            break
        assign_type = scopes.assign_type(node)
        if scopes.statement(assign_type) is mystmt:
            if assign_type is not mystmt or isinstance(assign_type, FILTER_BASE):
                found = [node]
            break
        optional = isinstance(assign_type, OPTIONAL_ASSIGNS)
        if optional and scopes.parent_of(assign_type, base):
            found, found_parents = [node], [parent(stmt)]
            continue
        if isinstance(assign_type, ast.NamedExpr):
            if_parent = scopes.first_ancestor(assign_type, ast.If)
            if if_parent is not None and scopes.first_ancestor(if_parent, ast.If) is not None:
                optional = False
                found.append(node)
                found_parents.append(parent(stmt))
            else:
                found, found_parents = [node], [parent(stmt)]
        index = next((i for i, item in enumerate(found_parents) if item is parent(stmt)), None)
        if index is not None:
            if scopes.parent_of(scopes.assign_type(found[index]), assign_type):
                continue
            if not (optional or are_exclusive(found[index], node)):
                del found_parents[index]
                del found[index]
        if are_exclusive(base, node):
            continue
        if is_assign_name(node):
            if isinstance(stmt, ast.ExceptHandler):
                if not scopes.parent_of(stmt, base):
                    continue
                found, found_parents = [], []
            elif not optional and mystmt is not None and parent(stmt) is parent(mystmt):
                found, found_parents = [], []
        elif isinstance(node, ast.Name):
            found, found_parents = [], []
            continue
        found.append(node)
        if isinstance(node, ast.arguments) or isinstance(parent(node), ast.arguments):
            found_parents.append(stmt)
        else:
            found_parents.append(parent(stmt))
    return found


def is_assign_name(node):
    return isinstance(node, ast.arg) or (isinstance(node, ast.Name) and type(node.ctx) is ast.Store)


def in_decorator(node):
    while node.parent is not None:
        parent = node.parent
        if isinstance(parent, (*FUNCTIONS, ast.ClassDef)) and is_decorator(node, parent):
            return True
        node = parent
    return False


def are_exclusive(first, second, exceptions=None):
    """True if the two nodes are in branches that never both run, such as an `if` body and its `else`."""
    first_parents = {}
    previous = first
    for node in ancestors(first):
        first_parents[node] = previous
        previous = node
    previous = second
    for node in ancestors(second):
        if node in first_parents:
            other = first_parents[node]
            if isinstance(node, ast.If) and exceptions is None:
                fields = {field_of(node, previous), field_of(node, other)}
                if "test" in fields:
                    return False
                return len(fields) == 2
            if isinstance(node, ast.Try):
                second_field, first_field = field_of(node, previous), field_of(node, other)
                if first_field != second_field:
                    return (
                        (second_field == "handlers" and first_field == "body" and catches(previous, exceptions))
                        or (second_field == "body" and first_field == "handlers" and catches(other, exceptions))
                        or {first_field, second_field} == {"handlers", "orelse"}
                    )
                if second_field == "handlers":
                    return previous is not other
            return False
        previous = node
    return False


def field_of(node, child):
    for field in ("test", "body", "handlers", "orelse", "finalbody"):
        value = getattr(node, field, None)
        if value is child or (type(value) is list and any(item is child for item in value)):
            return field
    return None


def catches(handler, exceptions):
    """astroid's ExceptHandler.catch: a bare `except` or no names given catches everything."""
    if handler.type is None or exceptions is None:
        return True
    return any(isinstance(node, ast.Name) and node.id in exceptions for node in ast.walk(handler.type))
