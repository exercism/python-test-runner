# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""List comprehensions passed to functions that could take a generator."""
import ast

from ..astutils import source, walk_in_order
from ..registry import on

CALLS_THAT_SHOULD_USE_GENERATOR = frozenset({"any", "all", "sum", "max", "min", "list", "tuple"})
ALWAYS_GENERATOR_CALLS = frozenset({"any", "all"})


@on(ast.Call)
def consider_using_generator(node, module):
    """Reports `any([...])`, `sum([...])` and similar calls with one list comprehension argument."""
    if not (isinstance(node.func, ast.Name) and node.func.id in CALLS_THAT_SHOULD_USE_GENERATOR
            and len(node.args) == 1 and isinstance(node.args[0], ast.ListComp)):
        return
    comprehension = node.args[0]
    if is_asynchronous(comprehension):
        return
    inside = source(comprehension)[1:-1]
    if node.keywords:
        inside = f"({inside}), " + ", ".join(source(keyword) for keyword in node.keywords)
    name = node.func.id
    symbol = "use-a-generator" if name in ALWAYS_GENERATOR_CALLS else "consider-using-generator"
    yield symbol, node, (name, inside)


def is_asynchronous(comprehension):
    """True if the comprehension would be an asynchronous generator as a generator expression.

    That happens with `async for`, or an `await` anywhere outside the outermost iterable.
    """
    if any(generator.is_async for generator in comprehension.generators):
        return True
    outermost = comprehension.generators[0].iter
    outermost_nodes = {id(node) for node in walk_in_order(outermost)}
    return any(isinstance(node, ast.Await) and id(node) not in outermost_nodes
               for node in walk_in_order(comprehension))
