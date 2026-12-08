# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/extensions/consider_refactoring_into_while_condition.py and
# pylint/checkers/utils.py. See NOTICE.

"""`while True:` loops that start by testing for a `break`."""
import ast

from ..registry import on

INVERSE_COMPARATORS = {
    ast.Eq: "!=", ast.NotEq: "==", ast.Lt: ">=", ast.GtE: "<", ast.Gt: "<=", ast.LtE: ">",
    ast.In: "not in", ast.NotIn: "in", ast.Is: "is not", ast.IsNot: "is",
}
LOWER_PRIORITY = (ast.Lambda, ast.UnaryOp, ast.BoolOp, ast.IfExp, ast.NamedExpr)


@on(ast.While)
def consider_refactoring_into_while_condition(node, module):
    if not (isinstance(node.test, ast.Constant) and node.test.value):
        return
    candidates = [test.test for test in breaking_tests(node.body)]
    if not candidates:
        return
    if len(candidates) == 1:
        suggestion = negated(candidates[0])
    else:
        suggestion = " and ".join(f"({negated(test)})" for test in candidates)
    yield "consider-refactoring-into-while-condition", node, (suggestion, ast.unparse(node.test))


def breaking_tests(body):
    """The `if` and `elif` statements at the start of the loop whose body starts with `break`."""
    found = []
    for statement in body:
        if not isinstance(statement, ast.If) or not isinstance(statement.body[0], ast.Break):
            break
        found.append(statement)
        branch = statement.orelse
        while branch and isinstance(branch[0], ast.If):
            found.append(branch[0])
            branch = branch[0].orelse
        if branch:
            break
    return [statement for statement in found if isinstance(statement.body[0], ast.Break)]


def negated(test):
    if isinstance(test, ast.UnaryOp):
        return ast.unparse(test.operand)
    if isinstance(test, ast.BoolOp):
        return f"not ({ast.unparse(test)})"
    if isinstance(test, ast.Compare):
        return f"{operand(test.left)} {INVERSE_COMPARATORS[type(test.ops[0])]} {operand(test.comparators[0])}"
    return f"not {ast.unparse(test)}"


def operand(node):
    return f"({ast.unparse(node)})" if isinstance(node, LOWER_PRIORITY) else ast.unparse(node)
