# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/classes/class_checker.py. See NOTICE.

"""Instance attributes set outside __init__, and attributes that hide a method."""
import ast
import re

from ..astutils import FUNCTIONS, dotted_name, frame_of, statement_of, walk_scope
from ..classes.attributes import instance_attributes
from ..classes.bases import ancestors, is_metaclass, runtime_class
from ..classes.members import class_names, first_parameter, method_type, owner_class
from ..config import DEFINING_ATTR_METHODS, MIXIN_CLASS_PATTERN
from ..registry import on

PRIVATE = re.compile(r"^_{2,10}.*[^_]+_?$")


@on(ast.ClassDef)
def attribute_defined_outside_init(node, module):
    if MIXIN_CLASS_PATTERN.match(node.name):
        return
    attributes = {name: list(nodes) for name, nodes in instance_attributes(node, module).items()}
    for name, calls in _setattr_names(node, module).items():
        attributes.setdefault(name, []).extend(calls)
    bases = ancestors(node, module)
    for name, nodes in attributes.items():
        nodes = [item for item in nodes if not isinstance(statement_of(item), (ast.Delete, ast.AugAssign))]
        if name == "__dict__" or not nodes or any(_is_defining_frame(frame_of(item, lambdas=True)) for item in nodes):
            continue
        if _has_member(node, bases, name, module) is not False or _set_by_parent(bases, name, module):
            continue
        if any(_called_in_defining_method(frame_of(item, lambdas=True), node, bases, module) for item in nodes):
            continue
        for item in nodes:
            yield "attribute-defined-outside-init", item, (name,)


@on(*FUNCTIONS)
def method_hidden(node, module):
    klass = owner_class(node)
    if klass is None or node.name == "__init__":
        return
    if any(not (isinstance(decorator, ast.Name) and decorator.id in ("staticmethod", "classmethod"))
           for decorator in node.decorator_list):
        return
    bases = ancestors(klass, module)
    for owner in (klass, *bases):
        if not isinstance(owner, ast.ClassDef):
            continue
        attribute = instance_attributes(owner, module).get(node.name)
        if attribute:
            break
    else:
        return
    for base in bases:
        if isinstance(base, ast.ClassDef):
            if node.name in instance_attributes(base, module) and PRIVATE.match(node.name):
                return
            if isinstance(class_names(base, module).get(node.name), FUNCTIONS):
                return
        elif runtime_class(base) is None or callable(getattr(runtime_class(base), node.name, None)):
            return
    yield "method-hidden", node, (module.name, attribute[0].lineno)


def _has_member(klass, bases, name, module):
    """True if the class or a base defines the name in its body, None if a base outside the file may."""
    if name in class_names(klass, module):
        return True
    for base in bases:
        if isinstance(base, ast.ClassDef):
            if name in class_names(base, module):
                return True
        elif runtime_class(base) is None:
            return None
        elif hasattr(runtime_class(base), name):
            return True
    return False


def _set_by_parent(bases, name, module):
    """True if a base class sets the attribute in a defining method, or in a method that one calls."""
    for base in bases:
        if not isinstance(base, ast.ClassDef):
            continue
        nodes = instance_attributes(base, module).get(name, ())
        frames = [frame_of(item, lambdas=True) for item in nodes]
        if any(_is_defining_frame(frame, names_only=True)
               or _called_in_defining_method(frame, base, ancestors(base, module), module) for frame in frames):
            return True
        if name in _setattr_names(base, module, defining_only=True):
            return True
    return False


def _called_in_defining_method(function, klass, bases, module):
    """True if a defining method of the class, such as __init__, calls `self.function()`.

    Like Pylint, this matches the method by name, so `self.helper.function()` counts too.
    """
    if not isinstance(function, FUNCTIONS):
        return False
    for name in DEFINING_ATTR_METHODS:
        owner = next((owner for owner in (klass, *bases) if isinstance(owner, ast.ClassDef)
                      and isinstance(class_names(owner, module).get(name), FUNCTIONS)), None)
        if owner is None:
            continue
        method = class_names(owner, module)[name]
        receiver = first_parameter(method)
        aliases = {}
        calls = []
        for node in ast.walk(method):
            if isinstance(node, ast.Call):
                calls.append(node.func)
            elif (isinstance(node, ast.Assign) and isinstance(node.value, ast.Attribute)
                  and _is_on_receiver(node.value.value, receiver)):
                aliases.update((target.id, node.value.attr) for target in node.targets if isinstance(target, ast.Name))
        for called in calls:
            if isinstance(called, ast.Attribute):
                if called.attr == function.name and _is_on_receiver(called.value, receiver):
                    return True
            elif isinstance(called, ast.Name) and aliases.get(called.id) == function.name:
                return True
    return False


def _is_on_receiver(expression, receiver):
    """True for `self`, `self.helper` and `super()`."""
    if isinstance(expression, ast.Call):
        return isinstance(expression.func, ast.Name) and expression.func.id == "super"
    name = dotted_name(expression)
    return name is not None and name.split(".")[0] == receiver


def _setattr_names(klass, module, defining_only=False):
    """{name: [calls]} for each `setattr(self, "name", value)` in the class's methods."""
    found = {}
    if is_metaclass(klass, module):
        return found
    for method in class_names(klass, module).values():
        if not isinstance(method, FUNCTIONS) or (defining_only and method.name not in DEFINING_ATTR_METHODS):
            continue
        if method_type(method, module) in ("classmethod", "staticmethod"):
            continue
        receiver = first_parameter(method)
        for call in walk_scope(method):
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "setattr"
                    and len(call.args) >= 3 and isinstance(call.args[0], ast.Name) and call.args[0].id == receiver
                    and isinstance(call.args[1], ast.Constant) and isinstance(call.args[1].value, str)
                    and not _binds_setattr(method, module)):
                found.setdefault(call.args[1].value, []).append(call)
    return found


def _binds_setattr(method, module):
    """True if the method or the module defines its own `setattr`."""
    for scope in (method, module.tree):
        for node in walk_scope(scope):
            if isinstance(node, (*FUNCTIONS, ast.ClassDef)) and node.name == "setattr":
                return True
            if isinstance(node, ast.Name) and node.id == "setattr" and not isinstance(node.ctx, ast.Load):
                return True
            if isinstance(node, (ast.Import, ast.ImportFrom)) and any(
                    (alias.asname or alias.name) == "setattr" for alias in node.names):
                return True
    return False


def _is_defining_frame(frame, names_only=False):
    """True for __init__ and the other defining methods, and for property setters."""
    if not isinstance(frame, FUNCTIONS):
        return False
    if frame.name in DEFINING_ATTR_METHODS:
        return True
    if names_only:
        return False
    return any(isinstance(decorator, ast.Attribute) and decorator.attr == "setter"
               for decorator in frame.decorator_list) or _is_classic_property_setter(frame)


def _is_classic_property_setter(function):
    """True if the class body passes the function as the setter in `name = property(getter, function)`."""
    klass = function.parent
    if not isinstance(klass, ast.ClassDef):
        return False
    for statement in klass.body:
        if not (isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Call)):
            continue
        call = statement.value
        if not (isinstance(call.func, ast.Name) and call.func.id == "property"):
            continue
        setter = call.args[1] if len(call.args) > 1 else None
        for keyword in call.keywords:
            if keyword.arg == "fset":
                setter = keyword.value
        if isinstance(setter, ast.Name) and setter.id == function.name:
            return True
    return False
