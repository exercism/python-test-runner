# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py and pylint/checkers/utils.py. See NOTICE.

"""Calls to list() and dict() that could be literals."""
import ast

from ..astutils import source
from ..names import refers_to_builtin
from ..registry import on

MAX_SUGGESTION_LENGTH = 64


@on(ast.Call)
def use_list_literal(node, module):
    if (isinstance(node.func, ast.Name) and node.func.id == "list" and not node.args and not node.keywords
            and refers_to_builtin(node.func, module)):
        yield "use-list-literal", node, None


@on(ast.Call)
def use_dict_literal(node, module):
    if (isinstance(node.func, ast.Name) and node.func.id == "dict" and not node.args
            and refers_to_builtin(node.func, module)):
        yield "use-dict-literal", node, (dict_literal_suggestion(node),)


def dict_literal_suggestion(call):
    """The dict literal for a dict() call's keywords, cut short after about 64 characters."""
    elements = [f'"{keyword.arg}": {source(keyword.value)}' for keyword in call.keywords if keyword.arg]
    elements += [f"**{source(keyword.value)}" for keyword in call.keywords if not keyword.arg]
    kept = []
    for element in elements:
        if kept and len(", ".join(kept)) >= MAX_SUGGESTION_LENGTH:
            break
        kept.append(element)
    suggestion = ", ".join(kept)
    return f"{{{suggestion}{', ... ' if len(suggestion) > MAX_SUGGESTION_LENGTH else ''}}}"
