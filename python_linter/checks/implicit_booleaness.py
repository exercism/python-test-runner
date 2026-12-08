# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/implicit_booleaness_checker.py and pylint/checkers/utils.py.
# See NOTICE.

"""len() and comparisons with empty literals used where a sequence's truth value would do."""
import ast

from ..astutils import source
from ..classes.bases import class_named
from ..classes.members import find_method
from ..names import name_values, refers_to_builtin
from ..registry import on
from ..values.containers import first_value
from ..values.inference import const_value
from ..values.kinds import first_kind, infer_kind

TEST_PARENTS = (ast.If, ast.While, ast.IfExp, ast.Assert)
LEN_SEQUENCE_KINDS = frozenset({"str", "tuple", "list", "set"})
COLLECTION_KINDS = frozenset({"tuple", "list", "dict", "dict-instance", "set"})
# Python's own types that define __bool__. Astroid gives None no __bool__, so None stays out.
KINDS_WITH_BOOL = frozenset({"int", "float", "bool", "complex", "range"})
COMPARISON_OPERATORS = (ast.Eq, ast.NotEq, ast.GtE, ast.Gt, ast.LtE, ast.Lt)
OPERATOR_TEXT = {ast.Eq: "==", ast.NotEq: "!=", ast.GtE: ">=", ast.Gt: ">", ast.LtE: "<=", ast.Lt: "<"}
LITERAL_DESCRIPTIONS = {ast.List: "list", ast.Tuple: "tuple", ast.Dict: "dict", ast.Constant: "str"}
EMPTY_LITERALS = {"list": "[]", "tuple": "()", "dict": "{}"}


def is_call_of_name(node, name):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name


@on(ast.Call)
def len_as_condition(node, module):
    """Reports `if len(items):` and similar tests of a sequence's length."""
    if not is_call_of_name(node, "len") or not node.args:
        return
    parent = node.parent
    while isinstance(parent, ast.BoolOp):
        parent = parent.parent
    if not is_test_condition(node, parent):
        return
    argument = node.args[0]
    if isinstance(argument, (ast.ListComp, ast.SetComp, ast.DictComp)):
        yield "use-implicit-booleaness-not-len", node, None
        return
    kind = first_kind(argument, module)
    if kind is None and isinstance(argument, ast.Name):
        first = first_value(argument, module)
        kind = infer_kind(first, module) if first is not None else None
    if isinstance(kind, ast.ClassDef):
        if is_sequence_class(kind, module):
            yield "use-implicit-booleaness-not-len", node, None
    elif kind == "range" or kind in LEN_SEQUENCE_KINDS:
        yield "use-implicit-booleaness-not-len", node, None


def is_test_condition(node, parent):
    """True if the node is inside the test of an if, while, assert or conditional expression, or a
    comprehension's condition, or inside bool()."""
    if isinstance(parent, TEST_PARENTS):
        return any(item is parent.test for item in (node, *ancestors_until(node, parent)))
    if isinstance(parent, ast.comprehension):
        return any(item is node for item in parent.ifs)
    return is_call_of_name(parent, "bool") and parent is not node


def ancestors_until(node, stop):
    node = node.parent
    while node is not None and node is not stop:
        yield node
        node = node.parent


@on(ast.UnaryOp)
def not_len(node, module):
    if isinstance(node.op, ast.Not) and is_call_of_name(node.operand, "len"):
        yield "use-implicit-booleaness-not-len", node, None


@on(ast.Compare)
def comparison_with_empty_literal(node, module):
    """Reports `items == []` and similar comparisons with an empty list, tuple or dict."""
    if len(node.ops) != 1 or not isinstance(node.ops[0], COMPARISON_OPERATORS):
        return
    left, right = node.left, node.comparators[0]
    left_is_empty, right_is_empty = is_empty_literal(left), is_empty_literal(right)
    if left_is_empty == right_is_empty:
        return
    target, literal = (left, right) if right_is_empty else (right, left)
    kind = infer_kind(target, module)
    if kind is None or not is_collection_or_without_bool(kind, module) or has_unknown_slice(target, module):
        return
    yield "use-implicit-booleaness-not-comparison", node, message_arguments(node, literal, target)


def has_unknown_slice(name, module):
    """True if the name is assigned a slice with a bound that astroid can't infer, which leaves its value unknown."""
    values = name_values(name, module) if isinstance(name, ast.Name) else None
    return any(isinstance(value, ast.Subscript) and isinstance(value.slice, ast.Slice) and any(
        bound is not None and const_value(bound, module)[0] is False
        for bound in (value.slice.lower, value.slice.upper, value.slice.step)) for value in values or ())


def is_empty_literal(node):
    return isinstance(node, (ast.List, ast.Tuple, ast.Set)) and not node.elts or (
        isinstance(node, ast.Dict) and not node.keys)


def is_sequence_class(cls, module):
    """True if a class defined in the file subclasses str, tuple, list or set and has no __bool__ method."""
    names = class_names(cls, module)
    return names is not None and bool(names & LEN_SEQUENCE_KINDS) and not defines_bool(cls, module)


def is_collection_or_without_bool(kind, module):
    """True if a value of this kind is a tuple, list, dict or set, or has no __bool__ method."""
    if isinstance(kind, ast.ClassDef):
        names = class_names(kind, module)
        return names is not None and (bool(names & COLLECTION_KINDS) or not defines_bool(kind, module))
    return kind in COLLECTION_KINDS or kind not in KINDS_WITH_BOOL


def class_names(cls, module, seen=()):
    """The names of a class defined in the file and of all its bases, or None if a base comes from elsewhere."""
    names = {cls.name, "object"}
    for base in cls.bases:
        if isinstance(base, ast.Name) and refers_to_builtin(base, module):
            names.add(base.id)
            continue
        definition = class_named(base, module)
        if definition is None or definition in seen:
            return None
        base_names = class_names(definition, module, (*seen, cls))
        if base_names is None:
            return None
        names |= base_names
    return names


def defines_bool(cls, module):
    return find_method(cls, "__bool__", module) is not None


def message_arguments(node, literal, target):
    description = LITERAL_DESCRIPTIONS.get(type(literal), "iterable")
    empty = EMPTY_LITERALS.get(description, "iterable")
    if isinstance(target, ast.Call):
        name = f"{source(target.func)}(...)"
    elif isinstance(target, (ast.Attribute, ast.Name)):
        name = source(target)
    else:
        name = "x"
    operator = OPERATOR_TEXT[type(node.ops[0])]
    if operator == "!=":
        suggestion = name if in_boolean_context(node) else f"bool({name})"
    else:
        suggestion = f"not {name}"
    return f"{name} {operator} {empty}", suggestion, description


def in_boolean_context(node):
    """True if the comparison's result is only tested for truth, as in an if test or a comprehension's condition."""
    current, parent = node, node.parent
    while parent is not None:
        if isinstance(parent, (ast.If, ast.While, ast.Assert, ast.IfExp)) and current is parent.test:
            return True
        if isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not):
            return True
        if isinstance(parent, ast.comprehension) and any(item is current for item in parent.ifs):
            return True
        if isinstance(parent, ast.GeneratorExp) and current is parent.elt and (
                is_call_of_name(parent.parent, "all") or is_call_of_name(parent.parent, "any")) and any(
                argument is parent for argument in parent.parent.args):
            return True
        if isinstance(parent, ast.Lambda) and current is parent.body and is_call_of_name(
                parent.parent, "filter") and any(argument is parent for argument in parent.parent.args):
            return True
        if is_call_of_name(parent, "bool") and any(argument is current for argument in parent.args):
            return True
        if not (isinstance(parent, ast.BoolOp) and any(value is current for value in parent.values)):
            return False
        current, parent = parent, parent.parent
    return False
