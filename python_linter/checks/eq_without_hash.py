# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/extensions/eq_without_hash.py. See NOTICE.

"""Classes that define __eq__ without __hash__."""
import ast

from ..registry import on


@on(ast.ClassDef)
def eq_without_hash(node, module):
    names = module.scopes.locals(node)
    if "__eq__" in names and "__hash__" not in names:
        yield "eq-without-hash", node, None
