# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""Helpers for reading the syntax tree. Every node has a `parent`, set by Module."""
import ast
import builtins

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
SCOPES = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda, *COMPREHENSIONS)
LOOPS = (ast.For, ast.AsyncFor, ast.While)
BUILTIN_NAMES = frozenset(dir(builtins))


def ancestors(node):
    node = node.parent
    while node is not None:
        yield node
        node = node.parent


def enclosing(node, *node_types):
    """The nearest ancestor of one of the given types, or None."""
    for ancestor in ancestors(node):
        if isinstance(ancestor, node_types):
            return ancestor
    return None


def scope_of(node):
    """The module, class, function, lambda or comprehension that the node is in."""
    return enclosing(node, *SCOPES)


def frame_of(node, lambdas=False):
    """The module, class or function that the node is in. With lambdas=True, a lambda counts too, as in astroid."""
    return enclosing(node, ast.Module, *DEFINITIONS, *((ast.Lambda,) if lambdas else ()))


def statement_of(node):
    """The statement that the node is part of. A statement is part of itself."""
    while not isinstance(node, ast.stmt):
        node = node.parent
    return node


def block_of(statement):
    """The list of statements that holds this statement, such as an `if` body."""
    parent = statement.parent
    for field in ("body", "orelse", "finalbody", "handlers", "cases"):
        block = getattr(parent, field, None)
        if isinstance(block, list) and any(item is statement for item in block):
            return block
    return None


def next_sibling(statement):
    block = block_of(statement)
    index = next(i for i, item in enumerate(block) if item is statement)
    return block[index + 1] if index + 1 < len(block) else None


def previous_sibling(statement):
    block = block_of(statement)
    index = next(i for i, item in enumerate(block) if item is statement)
    return block[index - 1] if index else None


def holds(block, node):
    """True if the list holds this very node."""
    return any(item is node for item in block)


def walk_scope(scope):
    """Every node inside a scope, without going into nested functions, classes or lambdas."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (*DEFINITIONS, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(node))


def docstring_node(node):
    """The string constant that is the docstring of a module, class or function, or None."""
    if node.body and isinstance(node.body[0], ast.Expr):
        value = node.body[0].value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            return value
    return None


def dotted_name(node):
    """'a.b.c' for a name or a chain of attributes on a name, or None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def decorator_names(definition):
    """The dotted name of each decorator. A decorator with arguments gives the name it calls."""
    names = []
    for decorator in definition.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        names.append(dotted_name(target))
    return names


def is_method(node):
    return isinstance(node, FUNCTIONS) and isinstance(node.parent, ast.ClassDef)


def same(first, second):
    """True if two nodes are the same code."""
    return ast.dump(first) == ast.dump(second)


def source(node):
    return ast.unparse(node)


def all_arguments(function):
    """Every parameter of a function or lambda, in order."""
    arguments = function.args
    found = [*arguments.posonlyargs, *arguments.args]
    if arguments.vararg:
        found.append(arguments.vararg)
    found.extend(arguments.kwonlyargs)
    if arguments.kwarg:
        found.append(arguments.kwarg)
    return found


def is_elif(node, module):
    """True if an `if` node was written as `elif`. The ast module gives `else: if` the same tree."""
    parent = node.parent
    if not (isinstance(node, ast.If) and isinstance(parent, ast.If) and len(parent.orelse) == 1
            and parent.orelse[0] is node):
        return False
    lines = module.lines
    return node.lineno <= len(lines) and lines[node.lineno - 1].startswith("elif", node.col_offset)


def walk_in_order(node):
    """The node and everything inside it, depth first in source order, as astroid's nodes_of_class gives them."""
    stack = [node]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def try_wrapper(node):
    """The nearest `try` or `except` that the node is in, crossing function boundaries as Pylint does."""
    while node.parent is not None and not isinstance(node.parent, (ast.Try, ast.ExceptHandler)):
        node = node.parent
    return node.parent


def exception_handlers(node, name):
    """The handlers of the `try` that the node is in that name the exception class, as Pylint finds them."""
    wrapper = try_wrapper(node)
    if not isinstance(wrapper, ast.Try):
        return []
    return [handler for handler in wrapper.handlers if handler.type is not None and any(
        isinstance(item, ast.Name) and item.id == name for item in ast.walk(handler.type))]


def in_lambda_body(node):
    """True if the node runs only when a lambda around it is called."""
    child = node
    for parent in ancestors(node):
        if isinstance(parent, (ast.stmt, ast.ExceptHandler)):
            return False
        if isinstance(parent, ast.Lambda) and child is parent.body:
            return True
        child = parent
    return False


def walk_all(children):
    """Every node in the given subtrees, each in source order."""
    for child in children:
        yield from walk_in_order(child)


def subscripts_in(children):
    return (node for node in walk_all(children) if isinstance(node, ast.Subscript))


def rebound_in_loop(name, loop, identifier=None):
    """True if the loop's body assigns the name (or `identifier`) again before this read of `name`."""
    identifier = identifier or name.id
    position = (name.lineno, name.col_offset)
    return any(isinstance(node, ast.Name) and node.id == identifier and isinstance(node.ctx, ast.Store)
               and (node.lineno, node.col_offset) < position for node in walk_all(loop.body))


def raises_not_implemented(function):
    """True if the function's first statement after any docstring raises NotImplementedError."""
    body = function.body
    if len(body) > 1 and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    first = body[0]
    if not isinstance(first, ast.Raise):
        return False
    exc = first.exc.func if isinstance(first.exc, ast.Call) else first.exc
    return isinstance(exc, ast.Name) and exc.id == "NotImplementedError"

