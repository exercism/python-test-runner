# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/docstring_checker.py. See NOTICE.

"""Missing and empty docstrings."""
import ast
import re

from ..astutils import FUNCTIONS, decorator_names, docstring_node, frame_of
from ..classes.inferred import overrides_method
from ..config import DOCSTRING_MIN_LENGTH
from ..registry import on

NO_DOCSTRING = re.compile("^_")
OVERLOAD = frozenset({"overload", "typing.overload"})
MISSING = {"module": "missing-module-docstring", "class": "missing-class-docstring"}


@on(ast.Module)
def module_docstring(node, module):
    yield from check_docstring("module", node, 1)


@on(ast.ClassDef)
def class_docstring(node, module):
    if not NO_DOCSTRING.match(node.name):
        yield from check_docstring("class", node, node)


@on(*FUNCTIONS)
def function_docstring(node, module):
    if NO_DOCSTRING.match(node.name) or is_setter_deleter_or_overload(node):
        return
    frame = frame_of(node)
    if isinstance(frame, ast.ClassDef):
        report_missing = not overrides_method(frame, node.name, module)
        yield from check_docstring("method", node, node, report_missing)
    elif isinstance(frame, ast.Module):
        yield from check_docstring("function", node, node)


def is_setter_deleter_or_overload(node):
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Attribute) and decorator.attr in ("setter", "deleter"):
            return True
    return any(name in OVERLOAD for name in decorator_names(node))


def check_docstring(node_type, node, where, report_missing=True):
    docstring = docstring_node(node)
    text = docstring.value if docstring is not None else dunder_doc(node)
    if text is None:
        if report_missing and long_enough(node_type, node) and not starts_with_string_method_call(node):
            yield MISSING.get(node_type, "missing-function-docstring"), where, None
    elif not text.strip():
        yield "empty-docstring", where, (node_type,)


def long_enough(node_type, node):
    if node_type == "module":
        return bool(node.body)
    # Astroid starts a decorated function at its first decorator, and a decorated class at the class line.
    first_line = node.decorator_list[0].lineno if node.decorator_list and node_type != "class" else node.lineno
    return last_line(node) - first_line >= DOCSTRING_MIN_LENGTH


def last_line(node):
    """The first line of the last simple statement in the node, as Pylint counts it."""
    for field in ("finalbody", "orelse", "handlers", "body"):
        block = getattr(node, field, None)
        if block:
            return last_line(block[-1])
    return node.lineno


def dunder_doc(node):
    """The value of a `__doc__ = <constant>` assignment in the node's own body, as a string."""
    for statement in node.body:
        if (isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Constant)
                and any(isinstance(target, ast.Name) and target.id == "__doc__" for target in statement.targets)):
            return str(statement.value.value)
    return None


def starts_with_string_method_call(node):
    """True for a body that opens with a call such as `"text {}".format(x)` in place of a docstring."""
    first = node.body[0] if node.body else None
    return (isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
            and isinstance(first.value.func, ast.Attribute)
            and isinstance(first.value.func.value, ast.Constant)
            and isinstance(first.value.func.value.value, (str, bytes)))
