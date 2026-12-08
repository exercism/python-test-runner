# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Adapted from astroid's nodes/node_ng.py, nodes/_base_nodes.py, nodes/node_classes.py and nodes/scoped_nodes/
# (LGPL-2.1-or-later, https://github.com/pylint-dev/astroid). See NOTICE.

"""An astroid-like view of the syntax tree: parents, children, scopes, frames, statements and line numbers."""
import ast
import bisect

from .astutils import FUNCTIONS, SCOPES, all_arguments
from .bindings import build_locals, generic_children

FRAMES = (ast.Module, *FUNCTIONS, ast.ClassDef, ast.Lambda)
STATEMENTS = (ast.stmt, ast.ExceptHandler)
TYPE_PARAMS = (ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)
NAMED_PATTERNS = (ast.MatchAs, ast.MatchStar, ast.MatchMapping)
# A walrus in these parents binds its name in the scope around the function, call or comprehension.
WALRUS_OUTER_PARENTS = (ast.arguments, ast.keyword, ast.comprehension)
MODULE_SCOPE_ATTRS = frozenset({"__name__", "__doc__", "__file__", "__path__", "__package__"})


class Scopes:
    def __init__(self, module):
        self.module = module
        self.root = module.tree
        self.future_imports = set()
        self._locals = {}
        self._names = {}
        self._scope = {}
        self._frame = {}
        self._statement = {}
        self._children = {}
        self._positions = None
        self._typed_queries = {}
        self._ifs = {}
        build_locals(self)

    def locals(self, scope):
        """The names bound in a scope, each with its binding nodes in astroid's order."""
        return self._locals.setdefault(scope, {})

    def all_scopes(self):
        """Each scope with its locals."""
        return self._locals.items()

    def name_node(self, node):
        """The name bound by an except handler, a match pattern or a type parameter, as a Store Name."""
        return self._names.get(node)

    def parent(self, node):
        parent = node.parent
        if type(parent) is ast.arg or type(parent) is ast.withitem:
            return parent.parent
        return parent

    def ancestors(self, node):
        node = self.parent(node)
        while node is not None:
            yield node
            node = self.parent(node)

    def parent_of(self, ancestor, node):
        """True if `ancestor` is a strict ancestor of `node`."""
        positions = self._positions or self._index()
        span, position = positions.get(ancestor), positions.get(node)
        if span is None or position is None:
            return any(parent is ancestor for parent in self.ancestors(node))
        return span[0] < position[0] < span[1]

    def if_ancestors(self, node):
        """The `if` statements around the node, innermost first."""
        found = self._ifs.get(node)
        if found is None:
            found = self._ifs[node] = [parent for parent in self.ancestors(node) if type(parent) is ast.If]
        return found

    def contains(self, types):
        """True if the file has a node of the given types."""
        if self._positions is None:
            self._index()
        return bool(self._typed_indexes(types))

    def first_ancestor(self, node, types):
        for parent in self.ancestors(node):
            if isinstance(parent, types):
                return parent
        return None

    def scope(self, node):
        found = self._scope.get(node)
        if found is None:
            found = self._scope[node] = self._outer(node, SCOPES, self.scope)
        return found

    def frame(self, node):
        found = self._frame.get(node)
        if found is None:
            found = self._frame[node] = self._outer(node, FRAMES, self.frame)
        return found

    def _outer(self, node, types, recurse):
        if isinstance(node, types):
            return node
        parent = self.parent(node)
        if isinstance(node, ast.NamedExpr) and isinstance(parent, WALRUS_OUTER_PARENTS):
            return recurse(self.parent(self.parent(parent)))
        if isinstance(parent, (*FUNCTIONS, ast.ClassDef)) and is_decorator(node, parent):
            return recurse(self.parent(parent))
        return recurse(parent)

    def statement(self, node):
        found = self._statement.get(node)
        if found is None:
            current = node
            while not isinstance(current, STATEMENTS):
                current = self.parent(current)
            found = self._statement[node] = current
        return found

    def lineno(self, node):
        """astroid's `lineno`: a decorated function starts at its first decorator."""
        if isinstance(node, FUNCTIONS) and node.decorator_list:
            return node.decorator_list[0].lineno
        if isinstance(node, ast.Module):
            return 0
        if isinstance(node, ast.arguments):
            lines = [argument.lineno for argument in all_arguments(node.parent)]
            return min(lines) if lines else None
        return getattr(node, "lineno", None)

    def fromlineno(self, node):
        if isinstance(node, FUNCTIONS):
            return self.lineno(node) + sum(d.end_lineno - d.lineno + 1 for d in node.decorator_list)
        line = self.lineno(node)
        if line is not None:
            return line
        current = node
        while line is None:
            children = self.children(current)
            if not children:
                break
            current = children[0]
            line = self.lineno(current)
        parent = self.parent(node)
        while line is None and parent is not None:
            line = self.lineno(parent)
            parent = self.parent(parent)
        return line or 0

    def children(self, node):
        """The child nodes in astroid's order. Docstrings and a class's metaclass are left out."""
        found = self._children.get(node)
        if found is None:
            found = self._children[node] = self._find_children(node)
        return found

    def _find_children(self, node):
        special = SPECIAL_CHILDREN.get(type(node))
        return special(self, node) if special else generic_children(node)

    def _children_with_name(self, node):
        name = self._names.get(node)
        if isinstance(node, ast.ExceptHandler):
            return [child for child in (node.type, name) if child is not None] + node.body
        if isinstance(node, ast.MatchAs):
            return [child for child in (node.pattern, name) if child is not None]
        if isinstance(node, ast.MatchMapping):
            return [*node.keys, *node.patterns, *([name] if name else [])]
        if isinstance(node, ast.MatchStar):
            return [name] if name else []
        return [child for child in (name, getattr(node, "bound", None), node.default_value) if child is not None]

    def nodes_of_class(self, node, types, skip=None):
        """The node and every node below it of the given types, without entering nodes of the `skip` types."""
        positions = self._positions or self._index()
        span = positions.get(node)
        if skip is not None or span is None:
            return list(self._walk_of_class(node, types, skip))
        start, end = span
        found = []
        for indexes in self._typed_indexes(types):
            found.extend(indexes[bisect.bisect_left(indexes, start):bisect.bisect_left(indexes, end)])
        if len(found) > 1:
            found.sort()
        preorder = self._preorder
        return [preorder[index] for index in found]

    def preorder(self):
        """Every node in astroid's order, and each node's span: its number and the number after its last descendant."""
        positions = self._positions or self._index()
        return self._preorder, positions

    def _walk_of_class(self, node, types, skip):
        stack = [node]
        while stack:
            current = stack.pop()
            if isinstance(current, types):
                yield current
            stack.extend(child for child in reversed(self.children(current)) if not (skip and isinstance(child, skip)))

    def _index(self):
        """Number the nodes in astroid's order, so that a node's descendants are the numbers in its span."""
        children = self.children
        self._preorder = preorder = []
        typed = {}
        stack = [self.root]
        while stack:
            node = stack.pop()
            preorder.append(node)
            found = children(node)
            if found:
                stack.extend(reversed(found))
        positions = {}
        for index in range(len(preorder) - 1, -1, -1):
            node = preorder[index]
            found = self._children[node]
            positions[node] = (index, positions[found[-1]][1] if found else index + 1)
            typed.setdefault(type(node), []).append(index)
        for indexes in typed.values():
            indexes.reverse()
        self._typed = typed
        self._positions = positions
        return positions

    def _typed_indexes(self, types):
        found = self._typed_queries.get(types)
        if found is None:
            found = self._typed_queries[types] = [indexes for kind, indexes in self._typed.items()
                                                  if issubclass(kind, types)]
        return found

    def assign_type(self, node):
        """The node that decides how a binding node assigns, such as its Assign, For or comprehension."""
        while isinstance(node, (ast.Name, ast.Tuple, ast.List, ast.Starred, ast.Attribute, ast.arg)):
            node = self.parent(node)
        return node


def _function_children(scopes, node):
    found = [*node.decorator_list, node.args]
    if node.returns is not None:
        found.append(node.returns)
    return found + node.type_params + body(node)


def _class_children(scopes, node):
    keywords = [keyword for keyword in node.keywords if keyword.arg != "metaclass"]
    return [*node.decorator_list, *node.bases, *keywords, *node.type_params, *body(node)]


def _dict_children(scopes, node):
    return [child for pair in zip(node.keys, node.values) for child in pair if child is not None]


def _with_children(scopes, node):
    items = [child for item in node.items for child in (item.context_expr, item.optional_vars) if child]
    return items + node.body


SPECIAL_CHILDREN = {
    ast.FunctionDef: _function_children,
    ast.AsyncFunctionDef: _function_children,
    ast.ClassDef: _class_children,
    ast.Module: lambda scopes, node: body(node),
    ast.arguments: lambda scopes, node: argument_children(node),
    ast.arg: lambda scopes, node: [],
    ast.Dict: _dict_children,
    ast.TypeAlias: lambda scopes, node: [node.name, *node.type_params, node.value],
    ast.With: _with_children,
    ast.AsyncWith: _with_children,
    **{kind: Scopes._children_with_name for kind in (ast.ExceptHandler, *NAMED_PATTERNS, *TYPE_PARAMS)},
}


def is_decorator(node, definition):
    return any(decorator is node for decorator in definition.decorator_list)


def body(node):
    """A module's, class's or function's statements without the docstring, the way astroid keeps them."""
    statements = node.body
    if statements and isinstance(statements[0], ast.Expr):
        value = statements[0].value
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            return statements[1:]
    return statements


def argument_children(arguments):
    found = list(arguments.posonlyargs)
    found += [a.annotation for a in arguments.posonlyargs if a.annotation]
    found += arguments.args + arguments.defaults + arguments.kwonlyargs
    found += [default for default in arguments.kw_defaults if default is not None]
    found += [a.annotation for a in arguments.args if a.annotation]
    for special in (arguments.vararg, arguments.kwarg):
        if special and special.annotation:
            found.append(special.annotation)
    found += [a.annotation for a in arguments.kwonlyargs if a.annotation]
    return found
