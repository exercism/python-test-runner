# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/utils.py. See NOTICE.

"""Pylint's is_defined_before: whether a name is bound by a parent node or earlier on the same line."""
import ast

from ...astutils import COMPREHENSIONS, FUNCTIONS, all_arguments
from ...bindings import bound_name

LINE_BLOCKS = (ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.ExceptHandler)


def is_defined_before(scopes, var_node):
    """True if a parent node (an `if`, `with`, loop, comprehension or function) or an earlier statement on
    the same line defines the name."""
    name = var_node.id
    for parent in scopes.ancestors(var_node):
        defnode = defnode_in_scope(scopes, var_node, name, parent)
        if defnode is None:
            continue
        if isinstance(parent, ast.Assign):
            return True
        defnode_scope = scopes.scope(defnode)
        if isinstance(defnode_scope, (*COMPREHENSIONS, ast.Lambda, *FUNCTIONS)):
            if isinstance(defnode_scope, FUNCTIONS):
                var_scope = scopes.scope(var_node)
                if var_scope is not defnode_scope and isinstance(var_scope, FUNCTIONS):
                    return False
            return True
        if scopes.lineno(defnode) < var_node.lineno:
            return True
        for ancestor in scopes.ancestors(defnode):
            if scopes.lineno(ancestor) == var_node.lineno and isinstance(ancestor, LINE_BLOCKS):
                return True
    statement = scopes.statement(var_node)
    line = scopes.fromlineno(statement)
    sibling = previous_sibling(scopes, statement)
    while sibling is not None and scopes.fromlineno(sibling) == line:
        if any(bound_name(node) == name for node in assign_names(scopes, sibling)):
            return True
        for imported in scopes.nodes_of_class(sibling, (ast.Import, ast.ImportFrom)):
            if name in [alias.asname or alias.name for alias in imported.names]:
                return True
        sibling = previous_sibling(scopes, sibling)
    return False


def assign_names(scopes, node):
    return [n for n in scopes.nodes_of_class(node, (ast.Name, ast.arg))
            if isinstance(n, ast.arg) or type(n.ctx) is ast.Store]


def previous_sibling(scopes, statement):
    parent = scopes.parent(statement)
    for field in ("body", "orelse", "finalbody", "handlers"):
        block = getattr(parent, field, None)
        if isinstance(block, list):
            for index, item in enumerate(block):
                if item is statement:
                    return block[index - 1] if index else None
    return None


def defnode_in_scope(scopes, var_node, name, scope):
    if isinstance(scope, ast.If):
        for node in scope.body:
            if isinstance(node, ast.Nonlocal) and name in node.names:
                return node
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == name:
                        return target
    elif isinstance(scope, (*COMPREHENSIONS, ast.For, ast.AsyncFor)):
        return next((n for n in assign_names(scopes, scope) if bound_name(n) == name), None)
    elif isinstance(scope, (ast.With, ast.AsyncWith)):
        targets = [item.optional_vars for item in scope.items if item.optional_vars is not None]
        return _defnode_in_targets(scopes, var_node, name, targets, scopes.scope(scope))
    elif isinstance(scope, ast.Assign):
        if any(scopes.parent_of(target, var_node) for target in scope.targets):
            return _defnode_in_targets(scopes, var_node, name, scope.targets, scopes.scope(scope))
    elif isinstance(scope, (ast.Lambda, *FUNCTIONS)):
        if any(argument.arg == name for argument in all_arguments(scope)):
            if scopes.parent_of(scope.args, var_node) and has_default(scope.args, name):
                return defnode_in_scope(scopes, var_node, name, scopes.parent(scope))
            return scope
        if getattr(scope, "name", None) == name:
            return scope
    elif isinstance(scope, ast.ExceptHandler):
        if scope.name == name:
            return scopes.name_node(scope)
    return None


def has_default(arguments, name):
    for index, argument in enumerate(arguments.kwonlyargs):
        if argument.arg == name:
            return arguments.kw_defaults[index] is not None
    positional = [*arguments.posonlyargs, *arguments.args]
    for index, argument in enumerate(positional):
        if argument.arg == name:
            return index - (len(positional) - len(arguments.defaults)) >= 0
    return False


def _defnode_in_targets(scopes, var_node, name, targets, scope):
    """The node binding the name in the targets before var_node: targets bind left to right."""
    for target in targets:
        for node in assign_names(scopes, target):
            if (node.lineno, node.col_offset) > (var_node.lineno, var_node.col_offset):
                return None
            if bound_name(node) == name and scopes.scope(node) is scope:
                return node
    return None


def is_default_argument(scopes, node, scope=None):
    """True if the name is in a default value of the function or lambda `scope`, or of its own scope."""
    if scope is None:
        scope = scopes.scope(node)
    if not isinstance(scope, (*FUNCTIONS, ast.Lambda)):
        return False
    arguments = scope.args
    defaults = [*arguments.defaults, *(d for d in arguments.kw_defaults if d is not None)]
    return any(name is node for default in defaults for name in scopes.nodes_of_class(default, ast.Name))
