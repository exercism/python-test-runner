# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""One Python file, parsed once and shared by every check."""
import ast
import io
import tokenize
from collections import defaultdict
from functools import cached_property
from pathlib import Path

# The parser reuses one instance of each of these for the whole tree, so they can't have a parent.
SHARED_NODES = (ast.expr_context, ast.operator, ast.cmpop, ast.boolop, ast.unaryop)


class Module:
    def __init__(self, source, filename):
        self.source = source
        self.filename = filename
        self.name = Path(filename).stem
        self.tree = ast.parse(source, filename)
        self.nodes = self._index()
        self.cache = {}

    def of_type(self, *node_types):
        """Every node of the given types, in no particular order."""
        for node_type in node_types:
            yield from self.nodes.get(node_type, ())

    @cached_property
    def lines(self):
        return self.source.splitlines()

    @cached_property
    def tokens(self):
        try:
            return list(tokenize.generate_tokens(io.StringIO(self.source).readline))
        except (tokenize.TokenError, SyntaxError):
            return []

    @cached_property
    def suppressions(self):
        from .suppressions import Suppressions
        return Suppressions(self)

    @cached_property
    def scopes(self):
        from .scopes import Scopes
        return Scopes(self)

    def _index(self):
        """Give every node a `parent` and group the nodes by type."""
        nodes = defaultdict(list)
        self.tree.parent = None
        stack = [self.tree]
        while stack:
            node = stack.pop()
            nodes[type(node)].append(node)
            for field in node._fields:
                value = getattr(node, field, None)
                if type(value) is list:
                    for item in value:
                        if isinstance(item, ast.AST):
                            item.parent = node
                            stack.append(item)
                elif isinstance(value, ast.AST) and not isinstance(value, SHARED_NODES):
                    value.parent = node
                    stack.append(value)
        return nodes


def per_file(compute):
    """Make compute(module) run once per file, the first time a check asks for it."""
    def cached(module):
        cache = module.cache
        if compute not in cache:
            cache[compute] = compute(module)
        return cache[compute]
    return cached


def per_node(compute):
    """Make compute(node, module) run once per node."""
    def cached(node, module):
        found = module.cache.get(compute)
        if found is None:
            found = module.cache[compute] = {}
        if node not in found:
            found[node] = compute(node, module)
        return found[node]
    return cached
