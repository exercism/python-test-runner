# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/strings.py and pylint/checkers/refactoring/recommendation_checker.py.
# See NOTICE.

"""F-strings without values, and formatting that an f-string could replace."""
import ast
import string
from _string import formatter_field_name_split

from ..astutils import FUNCTIONS, walk_scope
from ..names import resolve
from ..registry import on

FORMATTER = string.Formatter()


@on(ast.JoinedStr)
def f_string_without_interpolation(node, module):
    if isinstance(node.parent, ast.FormattedValue):
        return
    if not any(isinstance(value, ast.FormattedValue) for value in node.values):
        yield "f-string-without-interpolation", node, None


@on(ast.Constant)
def consider_using_f_string(node, module):
    """Reports a string formatted with `.format()` or `%`, as in `"{} items".format(count)`."""
    parent = node.parent
    if not isinstance(node.value, str) or isinstance(parent, ast.JoinedStr):
        return
    if isinstance(parent, ast.Attribute) and parent.attr == "format":
        if isinstance(parent.parent, ast.Call) and format_call_fits(node.value, parent.parent, module):
            yield "consider-using-f-string", node, None
    elif isinstance(parent, ast.BinOp) and isinstance(parent.op, ast.Mod) and percent_fits(parent, module):
        yield "consider-using-f-string", node, None


def format_call_fits(template, call, module):
    keyword_names = format_keyword_names(template)
    if keyword_names is None:
        return False
    if call.args:
        for argument in call.args:
            if isinstance(argument, ast.Starred) and has_several_items(argument.value, ast.List, module):
                return False
            if "\\" in ast.unparse(argument):
                return False
    else:
        for keyword in call.keywords:
            if keyword_names.count(keyword.arg) > 1:
                return False
            if has_several_items(keyword.value, ast.Dict, module) and len(keyword_names) > 1:
                return False
    return True


def percent_fits(operation, module):
    if "\\" in ast.unparse(operation.right):
        return False
    template = getattr(operation.left, "value", None)
    if not isinstance(template, str) or "{" in template or "}" in template:
        return False
    return not has_several_items(operation.right, (ast.Dict, ast.List), module)


def has_several_items(node, literal_types, module):
    """True if the node is, holds or returns a list or dict literal with more than one item."""
    node = inferred(node, module)
    if not isinstance(node, literal_types):
        return False
    return len(node.keys if isinstance(node, ast.Dict) else node.elts) > 1


def inferred(node, module):
    """The value of a node, following names and calls to functions in the file that have one return."""
    node = resolve(node, module)
    if isinstance(node, ast.Call):
        function = resolve(node.func, module)
        if not isinstance(function, FUNCTIONS):
            return None
        returns = [child for child in walk_scope(function) if isinstance(child, ast.Return)]
        if len(returns) != 1 or returns[0].value is None:
            return None
        node = resolve(returns[0].value, module)
    return node


def format_keyword_names(template):
    """The field names in a str.format template, Pylint's way, or None if the template is malformed."""
    try:
        return list(named_fields(template))
    except ValueError:
        return None


def named_fields(template):
    for name in field_names(template):
        if name and not name.isdigit():
            key, rest = formatter_field_name_split(name)
            list(rest)
            yield key


def field_names(template):
    for _, name, spec, conversion in FORMATTER.parse(template):
        if name is None and spec is None and conversion is None:
            continue
        yield name
        if spec:
            yield from field_names(spec)
