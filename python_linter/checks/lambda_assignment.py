# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/lambda_expressions.py. See NOTICE.

"""Lambdas assigned to names."""
import ast

from ..registry import on


@on(ast.Assign)
def unnecessary_lambda_assignment(node, module):
    target = node.targets[0]
    if isinstance(target, ast.Name) and isinstance(node.value, ast.Lambda):
        yield "unnecessary-lambda-assignment", node.value, None
    elif isinstance(target, ast.Tuple) and isinstance(node.value, (ast.Tuple, ast.List)):
        for name, value in zip(target.elts, node.value.elts):
            if isinstance(name, ast.Name) and isinstance(value, ast.Lambda):
                yield "unnecessary-lambda-assignment", value, None


@on(ast.NamedExpr)
def lambda_in_named_expression(node, module):
    if isinstance(node.value, ast.Lambda):
        yield "unnecessary-lambda-assignment", node.value, None
