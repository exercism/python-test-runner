# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/extensions/bad_builtin.py. See NOTICE.

"""Calls to the builtins listed in the bad-functions option."""
import ast

from ..astutils import DEFINITIONS, enclosing
from ..config import BAD_FUNCTIONS
from ..registry import on

HINTS = {"map": "Using a list comprehension can be clearer.", "filter": "Using a list comprehension can be clearer."}


@on(ast.Call)
def bad_builtin(node, module):
    if not isinstance(node.func, ast.Name) or node.func.id not in BAD_FUNCTIONS:
        return
    name = node.func.id
    frame = enclosing(node, ast.Module, ast.Lambda, *DEFINITIONS)
    if name in module.scopes.locals(frame) or name in module.scopes.locals(module.tree):
        return
    hint = HINTS.get(name)
    yield "bad-builtin", node, f"{name!r}. {hint}" if hint else repr(name)
