# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""`and` and `or` conditions that `in` or a simpler condition could replace."""
import ast
import operator

from ..astutils import source
from ..registry import on
from ..values.inference import COMPARE

EQUALITY_FOR = {ast.Or: ast.Eq, ast.And: ast.NotEq}
TEST_PARENTS = (ast.While, ast.If, ast.IfExp, ast.Assert)
BINARY_OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.BitAnd: operator.and_, ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
}
UNARY_OPERATORS = {ast.Not: operator.not_, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Invert: operator.invert}
UNKNOWN = object()


@on(ast.BoolOp)
def consider_using_in(node, module):
    equality = EQUALITY_FOR[type(node.op)]
    for value in node.values:
        if not (isinstance(value, ast.Compare) and len(value.ops) == 1 and isinstance(value.ops[0], equality)
                and not isinstance(value.left, ast.Call) and not isinstance(value.comparators[0], ast.Call)):
            return
    variables = None
    texts = []
    for value in node.values:
        sides = (value.left, value.comparators[0])
        names = {source(side) for side in sides if isinstance(side, (ast.Name, ast.Attribute))}
        variables = names if variables is None else variables & names
        texts.extend(source(side) for side in sides)
    if not variables:
        return
    variable = min(variables)
    texts = list(dict.fromkeys(texts))
    texts.remove(variable)
    values = ", ".join(texts) if len(texts) != 1 else texts[0] + ","
    yield "consider-using-in", node, (variable, "" if isinstance(node.op, ast.Or) else "not ", values)


@on(ast.BoolOp)
def simplifiable_condition(node, module):
    if not is_test_condition(node):
        return
    simplified, changed = simplify(node)
    if not changed:
        return
    arguments = (source(node), source(simplified))
    if any(isinstance(child, ast.Name) for child in ast.walk(simplified)):
        yield "simplifiable-condition", node, arguments
    else:
        yield "condition-evals-to-constant", node, arguments


def is_test_condition(node):
    parent = node.parent
    if isinstance(parent, TEST_PARENTS):
        return node is parent.test
    if isinstance(parent, ast.comprehension):
        return any(node is condition for condition in parent.ifs)
    return isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and parent.func.id == "bool"


def simplify(node):
    """Drop the operands that can't change the result, as Pylint does. Return the new node and whether it changed."""
    changed = False
    values = []
    for value in node.values:
        if isinstance(value, ast.BoolOp):
            value, inner_changed = simplify(value)
            changed = changed or inner_changed
        values.append(value)
    is_or = isinstance(node.op, ast.Or)
    kept = []
    for value in values:
        truth = UNKNOWN
        if not any(isinstance(child, ast.Name) for child in ast.walk(value)):
            truth = truth_value(value)
        if truth is UNKNOWN:
            kept.append(value)
        elif truth == is_or:
            kept = [value]
            break
    else:
        kept = kept or [ast.Constant(not is_or)]
    if len(kept) < len(values):
        changed = True
    if len(kept) == 1:
        return kept[0], changed
    return ast.BoolOp(op=node.op, values=kept), changed


def truth_value(node):
    """The truth of an expression made of literals, or UNKNOWN."""
    value = literal_value(node)
    if value is UNKNOWN:
        return UNKNOWN
    try:
        return bool(value)
    except Exception:
        return UNKNOWN


def literal_value(node):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return node.elts
    if isinstance(node, ast.Dict):
        return node.keys
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPERATORS:
        operand = literal_value(node.operand)
        return UNKNOWN if operand is UNKNOWN else apply(UNARY_OPERATORS[type(node.op)], operand)
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPERATORS:
        left, right = literal_value(node.left), literal_value(node.right)
        if UNKNOWN in (left, right) or isinstance(left, list) or isinstance(right, list):
            return UNKNOWN
        return apply(BINARY_OPERATORS[type(node.op)], left, right)
    if isinstance(node, ast.Compare):
        return compared_value(node)
    if isinstance(node, ast.BoolOp):
        values = [literal_value(value) for value in node.values]
        if UNKNOWN in values:
            return UNKNOWN
        result = values[0]
        for value in values[1:]:
            if bool(result) != isinstance(node.op, ast.And):
                break
            result = value
        return result
    return UNKNOWN


def compared_value(node):
    """Astroid evaluates a comparison of constants, except with `is` and `is not`."""
    operands = [literal_value(operand) for operand in (node.left, *node.comparators)]
    if UNKNOWN in operands or any(isinstance(operand, list) for operand in operands) or any(
            type(test) not in COMPARE for test in node.ops):
        return UNKNOWN
    result = True
    for test, left, right in zip(node.ops, operands, operands[1:]):
        found = apply(COMPARE[type(test)], left, right)
        if found is UNKNOWN:
            return UNKNOWN
        result = result and found
    return result


def apply(function, *operands):
    try:
        return function(*operands)
    except Exception:
        return UNKNOWN
