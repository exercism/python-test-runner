# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/basic_checker.py. See NOTICE.

"""Duplicate keys in dictionary displays and duplicate values in set displays."""
import ast

from ..registry import on


@on(ast.Dict)
def duplicate_key(node, module):
    seen = set()
    for key in node.keys:
        if isinstance(key, ast.Constant):
            value = key.value
        elif isinstance(key, ast.Attribute):
            value = ast.unparse(key)
        else:
            continue
        if value in seen:
            yield "duplicate-key", node, (value,)
        seen.add(value)


@on(ast.Set)
def duplicate_value(node, module):
    seen = set()
    for element in node.elts:
        if not isinstance(element, ast.Constant):
            continue
        if element.value in seen:
            yield "duplicate-value", node, (element.value,)
        seen.add(element.value)
