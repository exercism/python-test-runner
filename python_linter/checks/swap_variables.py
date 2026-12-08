# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Swaps through a temporary variable, which tuple unpacking could replace."""
import ast

from ..astutils import block_of
from ..registry import on


@on(ast.Assign)
def consider_swap_variables(node, module):
    block = block_of(node)
    index = next(index for index, statement in enumerate(block) if statement is node)
    if is_swap(block[index:index + 3]) and index in reported_swaps(block, index):
        yield "consider-swap-variables", node, None


def reported_swaps(block, last):
    """The indexes up to `last` where Pylint reports a swap. It skips a swap that shares a statement with one before."""
    reported = set()
    for index in range(last + 1):
        if index - 1 not in reported and index - 2 not in reported and is_swap(block[index:index + 3]):
            reported.add(index)
    return reported


def is_swap(assignments):
    """True for `temp = a; a = b; b = temp`."""
    if len(assignments) != 3 or not all(map(is_simple_assignment, assignments)):
        return False
    left = [assignment.targets[0].id for assignment in assignments]
    right = [assignment.value.id for assignment in assignments]
    return left[0] == right[-1] and left[1:] == right[:-1]


def is_simple_assignment(node):
    return (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Name))
