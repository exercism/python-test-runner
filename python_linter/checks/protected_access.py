# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/classes/class_checker.py and pylint/checkers/utils.py. See NOTICE.

"""Use of a protected member from outside its class."""
import ast

from ..astutils import FUNCTIONS, frame_of, statement_of
from ..classes.attributes import instance_attributes
from ..classes.bases import ancestors
from ..classes.members import class_names, first_parameter, method_type, owner_class
from ..config import EXCLUDE_PROTECTED
from ..dunder_methods import SPECIAL_METHODS
from ..registry import on


@on(ast.Attribute)
def protected_access(node, module):
    if not _is_protected(node.attr) or _is_first_parameter(node.value, module):
        return
    is_first_target = isinstance(node.parent, ast.Assign) and node.parent.targets[0] is node
    if not (isinstance(node.ctx, ast.Load) or is_first_target):
        return
    if not _in_annotation(node) and _is_client_access(node, module):
        yield "protected-access", node, node.attr


def _is_protected(name):
    return (name[0] == "_" and name != "_" and not (name.startswith("__") and name.endswith("__"))
            and name not in EXCLUDE_PROTECTED)


def _is_client_access(node, module):
    """True unless the access comes from the class itself, one of its bases, or a case Pylint allows."""
    frame = frame_of(node, lambdas=True)
    klass = frame
    while not isinstance(klass, ast.ClassDef):
        if isinstance(klass, ast.Module):
            return True
        klass = frame_of(klass, lambdas=True)
    expression = node.value
    if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name) and expression.func.id == "super":
        return False
    if _is_type_of_first_parameter(expression, module):
        return False
    callee = _outside_name(ast.unparse(expression).split("."), klass)
    if callee is None:
        return False
    bases = {ast.unparse(base.value) for base in klass.bases if isinstance(base, ast.Subscript)}
    bases.update(ast.unparse(base) for base in klass.bases)
    if callee in bases or _is_property_assignment(node):
        return False
    if _is_own_instance_in_classmethod(node, frame, klass, module):
        return False
    return node.attr.startswith("__") or getattr(frame, "name", None) not in SPECIAL_METHODS


def _outside_name(parts, klass):
    """The part of a dotted name that leaves the enclosing classes, or None.

    Inside class Inner, nested in class Outer, `Outer.Inner` gives None and `Other.Inner` gives 'Other'.
    """
    for callee in reversed(parts):
        if klass is None or callee != klass.name:
            return callee
        klass = frame_of(klass, lambdas=True)
        klass = klass if isinstance(klass, ast.ClassDef) else None
    return None


def _is_first_parameter(expression, module):
    """True if the expression is the first parameter of the method that it is in, such as `self` or `cls`.

    A static method has no such parameter.
    """
    if not isinstance(expression, ast.Name):
        return False
    method = expression.parent
    while method is not None and not (isinstance(method, FUNCTIONS) and owner_class(method) is not None):
        method = method.parent
    if method is None or method_type(method, module) == "staticmethod":
        return False
    return expression.id == first_parameter(method)


def _is_type_of_first_parameter(expression, module):
    """True for `type(self)` and `self.__class__`."""
    if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name) and expression.func.id == "type":
        return len(expression.args) == 1 and not expression.keywords and _is_first_parameter(expression.args[0], module)
    return (isinstance(expression, ast.Attribute) and expression.attr == "__class__"
            and _is_first_parameter(expression.value, module))


def _in_annotation(node):
    current, parent = node, node.parent
    while not isinstance(parent, ast.Module):
        if isinstance(parent, (ast.AnnAssign, ast.arg)) and parent.annotation is current:
            return True
        if isinstance(parent, FUNCTIONS) and parent.returns is current:
            return True
        current, parent = parent, parent.parent
    return False


def _is_property_assignment(node):
    """True for `name = property(...)` in a class body, where the property reads a protected member."""
    statement = statement_of(node)
    return (isinstance(statement, ast.Assign) and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name) and isinstance(statement.parent, ast.ClassDef)
            and isinstance(statement.value, ast.Call) and isinstance(statement.value.func, ast.Name)
            and statement.value.func.id == "property")


def _is_own_instance_in_classmethod(node, frame, klass, module):
    """True for `instance._x` in a class method, where `instance = cls()` and the class has `_x`.

    An assignment such as `instance._x = 1` gives the class `_x`.
    """
    if not isinstance(frame, FUNCTIONS) or (method_type(frame, module) != "classmethod"
                                            and frame.name != "__class_getitem__"):
        return False
    owners = [klass, *(base for base in ancestors(klass, module) if isinstance(base, ast.ClassDef))]
    if isinstance(node.ctx, ast.Load) and not _is_member(node.attr, owners, module):
        return False
    expression = node.value
    if isinstance(expression, ast.Name):
        assignments = [statement.value for statement in ast.walk(frame) if isinstance(statement, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == expression.id
                               for target in statement.targets)]
        if len(assignments) != 1:
            return False
        expression = assignments[0]
    return (isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name)
            and expression.func.id in (first_parameter(frame), klass.name))


def _is_member(name, owners, module):
    return any(name in class_names(owner, module) or name in instance_attributes(owner, module) for owner in owners)
