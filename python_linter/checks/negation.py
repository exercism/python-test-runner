# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/not_checker.py. See NOTICE.

"""Negations that cancel out or that a reversed comparison operator can replace."""
import ast

from ..astutils import FUNCTIONS, enclosing
from ..classes.inferred import inferred_ancestors
from ..registry import on
from ..values.node_types import node_type

REVERSED = {ast.Lt: ">=", ast.LtE: ">", ast.Eq: "!=", ast.In: "not in", ast.Is: "is not",
            ast.GtE: "<", ast.Gt: "<=", ast.NotEq: "==", ast.NotIn: "in", ast.IsNot: "is"}
# Sets are only partly ordered, so `not a <= b` means something different from `a > b`.
UNORDERED = (set, frozenset)


@on(ast.UnaryOp)
def unnecessary_negation(node, module):
    if not isinstance(node.op, ast.Not):
        return
    operand = node.operand
    if isinstance(operand, ast.UnaryOp) and isinstance(operand.op, ast.Not):
        yield "unnecessary-negation", node, (ast.unparse(node), ast.unparse(operand.operand))
    elif isinstance(operand, ast.Compare) and len(operand.ops) == 1 and type(operand.ops[0]) in REVERSED:
        right = operand.comparators[0]
        if isinstance(operand.ops[0], ast.Eq) and is_in_ne_method(node):
            return
        if all(has_ordered_type(side, module) for side in (operand.left, right)):
            suggestion = f"{ast.unparse(operand.left)} {REVERSED[type(operand.ops[0])]} {ast.unparse(right)}"
            yield "unnecessary-negation", node, (ast.unparse(node), suggestion)


def is_in_ne_method(node):
    function = enclosing(node, ast.Lambda, *FUNCTIONS, ast.ClassDef)
    return isinstance(function, FUNCTIONS) and function.name == "__ne__"


def has_ordered_type(node, module):
    """True if the node has one known value that isn't a set, as Pylint's node_type requires."""
    inferred = node_type(node, module)
    if inferred is None or inferred.kind == "set":
        return False
    if inferred.kind != "instance":
        return True
    if isinstance(inferred.value, type):
        return not issubclass(inferred.value, UNORDERED)
    return not any(isinstance(ancestor, type) and issubclass(ancestor, UNORDERED)
                   for ancestor in inferred_ancestors(inferred.value, module)[0])
