# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/extensions/set_membership.py. See NOTICE.

"""Membership tests against a literal list or tuple of constants."""
import ast

from ..registry import on


@on(ast.Compare)
def use_set_for_membership(node, module):
    for op, comparator in zip(node.ops, node.comparators):
        if (isinstance(op, ast.In) and isinstance(comparator, (ast.List, ast.Tuple))
                and all(isinstance(item, ast.Constant) for item in comparator.elts)):
            yield "use-set-for-membership", comparator, None
