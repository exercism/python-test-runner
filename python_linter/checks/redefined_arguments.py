# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Loop variables, `with ... as` names and `except ... as` names that reuse a parameter's name."""
import ast

from ..astutils import FUNCTIONS, all_arguments, scope_of
from ..config import DUMMY_VARIABLES
from ..registry import on


@on(ast.For)
def loop_variable_redefines_argument(node, module):
    yield from redefined_arguments(stored_names(node.target), node)


@on(ast.With)
def with_name_redefines_argument(node, module):
    for item in node.items:
        if item.optional_vars is not None:
            yield from redefined_arguments(stored_names(item.optional_vars), node)


@on(ast.ExceptHandler)
def exception_name_redefines_argument(node, module):
    if node.name:
        yield from redefined_arguments([(node.name, node)], node)


def stored_names(target):
    return [(name.id, name) for name in ast.walk(target)
            if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)]


def redefined_arguments(names, statement):
    scope = scope_of(statement)
    if not isinstance(scope, FUNCTIONS):
        return
    parameters = {argument.arg for argument in all_arguments(scope)}
    for name, where in names:
        if name in parameters and not DUMMY_VARIABLES.match(name):
            yield "redefined-argument-from-local", where, (name,)
