# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""`if` statements and expressions that a boolean, `min` or `max` could replace."""
import ast

from ..astutils import is_elif, source
from ..registry import on

INVERSE_COMPARATORS = {ast.Lt: ast.GtE, ast.Gt: ast.LtE, ast.LtE: ast.Gt, ast.GtE: ast.Lt}


@on(ast.If)
def simplifiable_if_statement(node, module):
    if len(node.body) != 1 or len(node.orelse) != 1 or is_elif(node, module):
        return
    first, other = node.body[0], node.orelse[0]
    if isinstance(first, ast.Return) and isinstance(other, ast.Return):
        reduced_to = "'return bool(test)'"
    elif isinstance(first, ast.Assign) and isinstance(other, ast.Assign):
        first_targets = sorted(target.id for target in first.targets if isinstance(target, ast.Name))
        other_targets = sorted(target.id for target in other.targets if isinstance(target, ast.Name))
        if not (first_targets and other_targets) or first_targets != other_targets:
            return
        reduced_to = "'var = bool(test)'"
    else:
        return
    # Pylint leaves `if test: x = False else: x = True` alone, because `not test` is often harder to read.
    if is_bool_constant(first.value) and is_bool_constant(other.value) and first.value.value:
        yield "simplifiable-if-statement", node, (reduced_to,)


@on(ast.IfExp)
def simplifiable_if_expression(node, module):
    if not (is_bool_constant(node.body) and is_bool_constant(node.orelse)):
        return
    test = "test" if isinstance(node.test, ast.Compare) else "bool(test)"
    if node.body.value and not node.orelse.value:
        yield "simplifiable-if-expression", node, (f"'{test}'",)
    elif not node.body.value and node.orelse.value:
        yield "simplifiable-if-expression", node, ("'not test'",)


@on(ast.If)
def consider_using_min_max_builtin(node, module):
    """Report `if a < b: a = b`, which `a = max(a, b)` could replace."""
    if node.orelse or len(node.body) != 1 or is_elif(node, module):
        return
    test, assign = node.test, node.body[0]
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and not isinstance(test.left, ast.Subscript)
            and isinstance(assign, ast.Assign) and len(assign.targets) == 1
            and isinstance(assign.targets[0], (ast.Name, ast.Attribute))):
        return
    target = simple_text(assign.targets[0])
    value = simple_text(assign.value)
    left = simple_text(test.left)
    right = simple_text(test.comparators[0])
    operator = type(test.ops[0])
    if left != target:
        if right != target:
            return
        operator = INVERSE_COMPARATORS.get(operator)
    if value not in (right, left):
        return
    if operator in (ast.Lt, ast.LtE):
        yield "consider-using-max-builtin", node, (f"{target} = max({target}, {value})",)
    elif operator in (ast.Gt, ast.GtE):
        yield "consider-using-min-builtin", node, (f"{target} = min({target}, {value})",)


def is_bool_constant(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, bool)


def simple_text(node):
    """A name, the value of a constant, or else the source of the expression."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Constant):
        return str(node.value)
    return source(node)
