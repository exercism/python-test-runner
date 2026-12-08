# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/utils.py and astroid's nodes/scoped_nodes/scoped_nodes.py
# (LGPL-2.1-or-later, https://github.com/pylint-dev/astroid). See NOTICE.

"""What astroid works out about the file's functions and classes: methods and ancestors."""
import ast

from .inference import binding_of


def is_method(scopes, function):
    return isinstance(scopes.frame(scopes.parent(function)), ast.ClassDef)


def class_ancestors(scopes, klass, seen=None):
    """The classes of the file that `klass` inherits from, in astroid's order."""
    seen = set() if seen is None else seen
    for base in klass.bases:
        parent = binding_of(scopes, base) if isinstance(base, ast.Name) else None
        if isinstance(parent, ast.ClassDef) and parent not in seen:
            seen.add(parent)
            yield parent
            yield from class_ancestors(scopes, parent, seen)
