# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/ellipsis_checker.py. See NOTICE.

"""An `...` statement that a docstring or another statement makes unnecessary."""
import ast

from ..astutils import docstring_node, dotted_name, scope_of
from ..registry import on

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
DOCUMENTED = (ast.Module, ast.ClassDef, *FUNCTIONS)
PROTOCOL_MODULES = frozenset({"typing", "typing_extensions"})


@on(ast.Constant)
def unnecessary_ellipsis(node, module):
    if node.value is not Ellipsis or not isinstance(node.parent, ast.Expr):
        return
    scope = node.parent.parent
    has_docstring = isinstance(scope, DOCUMENTED) and docstring_node(scope) is not None
    body = scope.body[1:] if has_docstring else scope.body
    only_statement = len(body) == 1 and body[0] is node.parent
    if isinstance(scope, FUNCTIONS) and only_statement and is_protocol(scope_of(scope), module):
        return
    if (has_docstring and not isinstance(scope, ast.Module)) or len(body) > 1:
        yield "unnecessary-ellipsis", node, None


def is_protocol(node, module):
    """True for a class that names typing.Protocol among its bases."""
    if not isinstance(node, ast.ClassDef):
        return False
    for base in node.bases:
        name = dotted_name(base.value if isinstance(base, ast.Subscript) else base)
        if name in {"typing.Protocol", "typing_extensions.Protocol"}:
            return True
        if name == "Protocol" and imports_protocol(module):
            return True
    return False


def imports_protocol(module):
    return any(statement.module in PROTOCOL_MODULES and any(alias.name == "Protocol" and alias.asname is None
                                                            for alias in statement.names)
               for statement in module.of_type(ast.ImportFrom))
