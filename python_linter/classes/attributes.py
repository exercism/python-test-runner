# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/classes/class_checker.py, and adapted from astroid's ClassDef
# (LGPL-2.1-or-later, https://github.com/pylint-dev/astroid). See NOTICE.

"""The attributes that a class's instances get, from assignments such as `self.name = value`."""
import ast
from collections import defaultdict

from ..astutils import FUNCTIONS, scope_of, walk_scope
from ..module import per_file
from ..names import resolve
from .bases import class_named, is_metaclass, local_class
from .members import first_parameter, instance_class, method_type, owner_class, self_parameter_class


def instance_attributes(klass, module):
    """{name: [Attribute nodes]} for every assignment to an attribute of an instance of the class, in source order.

    That is `self.name = ...` in the class's methods, and `instance.name = ...` after `instance = Klass()`.
    """
    return _instance_attributes(module).get(klass, {})


@per_file
def _instance_attributes(module):
    found = defaultdict(lambda: defaultdict(list))
    for node in module.of_type(ast.Attribute):
        if isinstance(node.ctx, ast.Store) and isinstance(node.value, ast.Name):
            klass = _instance_class(node.value, module)
            if klass is not None:
                found[klass][node.attr].append(node)
    for attributes in found.values():
        for nodes in attributes.values():
            nodes.sort(key=lambda node: (node.lineno, node.col_offset))
    return found


def _instance_class(name, module):
    """The class of this file that the name holds an instance of, or None.

    The name is `self` in a method, or a variable assigned once from a call such as `Klass()` or `cls()`.
    """
    method = _binding_function(name)
    if method is not None:
        klass = owner_class(method)
        if (klass is None or first_parameter(method) != name.id or method_type(method, module) != "method"
                or is_metaclass(klass, module)):
            return None
        return klass
    scope = scope_of(name)
    bindings = [node for node in walk_scope(scope)
                if isinstance(node, ast.Name) and node.id == name.id and not isinstance(node.ctx, ast.Load)]
    if len(bindings) != 1 or not isinstance(bindings[0].parent, ast.Assign):
        return None
    call = bindings[0].parent.value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)):
        return None
    if isinstance(scope, FUNCTIONS) and call.func.id == first_parameter(scope):
        klass = owner_class(scope)
        return klass if klass is not None and method_type(scope, module) == "classmethod" else None
    return local_class(call.func.id, bindings[0].parent, module) or None


def _binding_function(name):
    """The innermost function or lambda that has the name as a parameter, or None."""
    node = name.parent
    while node is not None:
        if isinstance(node, (*FUNCTIONS, ast.Lambda)):
            arguments = node.args
            names = [argument.arg for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs)]
            names += [argument.arg for argument in (arguments.vararg, arguments.kwarg) if argument]
            if name.id in names:
                return node if isinstance(node, FUNCTIONS) else None
        node = node.parent
    return None


def instance_attribute_values(cls, attr, module):
    """The values assigned to `self.attr` in the class's methods, or None if it is set any other way."""
    values = []
    for node in module.of_type(ast.Attribute):
        if node.attr != attr or isinstance(node.ctx, ast.Load):
            continue
        assign = node.parent
        if not (isinstance(assign, ast.Assign) and len(assign.targets) == 1 and assign.targets[0] is node):
            return None
        owner = resolve(node.value, module) if isinstance(node.value, ast.Name) else None
        if not isinstance(owner, ast.arg) or self_parameter_class(owner) is not cls:
            return None
        values.append(assign.value)
    return values


def attribute_values(node, module):
    """The values an attribute read can hold, for `self.name` in a method or `Class.name` for a class in the file.

    For `self.name` these are the values assigned to it in the class's methods, or else in the class body.
    Returns None if there are none, or one of the assignments isn't plain.
    """
    if not isinstance(node.value, ast.Name):
        return None
    cls = instance_class(node.value, module)
    if cls is None:
        definition = class_named(node.value, module)
        return _class_attribute_values(definition, node.attr) or None if definition is not None else None
    values = []
    for statement in ast.walk(cls):
        if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
            for target in targets:
                if (isinstance(target, ast.Attribute) and target.attr == node.attr
                        and isinstance(target.value, ast.Name) and target.value.id == node.value.id):
                    values.append(statement.value if not isinstance(statement, ast.AugAssign) else None)
    values = values or _class_attribute_values(cls, node.attr)
    if not values or any(value is None for value in values):
        return None
    return values


def _class_attribute_values(cls, name):
    return [statement.value for statement in cls.body if isinstance(statement, ast.Assign)
            for target in statement.targets if isinstance(target, ast.Name) and target.id == name]
