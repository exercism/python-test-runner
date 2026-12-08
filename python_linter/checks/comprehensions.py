# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Comprehensions that only copy their iterable, and set() around a list comprehension."""
import ast

from ..astutils import source
from ..registry import on
from ..values.kinds import infer_kind

CONSTRUCTORS = {ast.ListComp: "list", ast.SetComp: "set", ast.DictComp: "dict"}


@on(ast.comprehension)
def unnecessary_comprehension(node, module):
    """Reports `[x for x in items]` and `{k: v for k, v in pairs}`, which list(), set() or dict() could make."""
    parent = node.parent
    if isinstance(parent, ast.GeneratorExp) or node.ifs or len(parent.generators) != 1 or node.is_async:
        return
    if isinstance(parent, ast.DictComp):
        if not (isinstance(node.target, ast.Tuple) and all(isinstance(elt, ast.Name) for elt in node.target.elts)
                and isinstance(parent.key, ast.Name) and isinstance(parent.value, ast.Name)):
            return
        expressions = [parent.key.id, parent.value.id]
        targets = [elt.id for elt in node.target.elts]
    else:
        expressions = element_names(parent.elt)
        if expressions is None:
            return
        targets = target_names(node.target)
    if expressions and expressions == targets:
        yield "unnecessary-comprehension", parent, (suggestion(node, module),)


def element_names(element):
    """The element's name, or a list of names for a tuple of names. A tuple of anything else gives None."""
    if isinstance(element, ast.Name):
        return element.id
    if isinstance(element, ast.Tuple):
        if not all(isinstance(elt, ast.Name) for elt in element.elts):
            return None
        return [elt.id for elt in element.elts]
    return []


def target_names(target):
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Tuple):
        return [elt.id for elt in target.elts if isinstance(elt, ast.Name)]
    return []


def suggestion(node, module):
    """The call to suggest, such as `list(items)`, `dict(d)` for `d.items()` or `dict(d.keys())` for a dict."""
    iterable = node.iter
    if isinstance(node.parent, ast.DictComp):
        if (isinstance(iterable, ast.Call) and isinstance(iterable.func, ast.Attribute)
                and iterable.func.attr == "items" and not iterable.args
                and infer_kind(iterable.func.value, module) == "dict"):
            return f"dict({source(iterable.func.value)})"
        if infer_kind(iterable, module) == "dict":
            return f"dict({source(iterable)}.keys())"
    return f"{CONSTRUCTORS[type(node.parent)]}({source(iterable)})"


@on(ast.Call)
def consider_using_set_comprehension(node, module):
    if (isinstance(node.func, ast.Name) and node.func.id == "set" and node.args
            and isinstance(node.args[0], ast.ListComp)):
        yield "consider-using-set-comprehension", node, None
