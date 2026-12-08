# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""The class of the value an expression gives, as a builtin type or a class of the file."""
import ast
import builtins
import types

from ..astutils import FUNCTIONS, scope_of, walk_scope
from ..classes.attributes import instance_attribute_values
from ..classes.members import is_plain_class, member_bindings, self_parameter_class
from ..names import is_builtin_call, refers_to_builtin, resolve

MAX_DEPTH = 8
LITERAL_TYPES = {
    ast.List: list, ast.Tuple: tuple, ast.Dict: dict, ast.Set: set, ast.JoinedStr: str,
    ast.ListComp: list, ast.SetComp: set, ast.DictComp: dict, ast.GeneratorExp: types.GeneratorType,
}
BUILTIN_TYPES = frozenset({
    list, tuple, dict, set, frozenset, str, bytes, bytearray, int, float, complex, bool, range, slice,
})


def instance_type(expr, module, depth=0):
    """The class of the value an expression gives: a ClassDef from this file, a builtin type, or None.

    Unlike infer_kind in kinds.py, an f-string gives str and a comprehension gives its container.
    """
    value = resolve(expr, module)
    if isinstance(value, ast.Constant):
        return type(value.value)
    if type(value) in LITERAL_TYPES:
        return LITERAL_TYPES[type(value)]
    if isinstance(value, ast.arg):
        return self_parameter_class(value)
    if isinstance(value, ast.Attribute):
        return property_type(value, module, depth)
    if isinstance(value, ast.Call):
        func = value.func
        if isinstance(func, ast.Name) and refers_to_builtin(func, module):
            kind = getattr(builtins, func.id)
            return kind if kind in BUILTIN_TYPES else None
        called = resolve(func, module)
        if isinstance(called, ast.ClassDef) and is_plain_class(called, module):
            return called
        if isinstance(called, FUNCTIONS) and not isinstance(called.parent, ast.ClassDef):
            return result_type(called, module, depth + 1)
    return None


def property_type(attribute, module, depth):
    """The class of what a property gives, for a property of a class from this file."""
    cls = instance_type(attribute.value, module, depth + 1)
    members = member_bindings(cls, attribute.attr, module) if isinstance(cls, ast.ClassDef) else None
    if not isinstance(members, list) or len(members) != 1 or members[0][0] != "definition":
        return None
    function = members[0][1]
    decorators = [ast.unparse(decorator) for decorator in function.decorator_list]
    if decorators != ["property"] or instance_attribute_values(cls, attribute.attr, module) != []:
        return None
    return returned_type(function, module, depth + 1)


def result_type(function, module, depth=0):
    """The class of what calling a function from this file gives, or None if that isn't clear."""
    if isinstance(function, ast.AsyncFunctionDef) or function.decorator_list:
        return None
    return returned_type(function, module, depth)


def returned_type(function, module, depth):
    """The class of what a function's body returns, or None if that isn't clear.

    A generator function gives GeneratorType, and a function with no return statement gives NoneType.
    """
    if depth > MAX_DEPTH:
        return None
    values = []
    for node in walk_scope(function):
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return types.GeneratorType
        if isinstance(node, ast.Return):
            values.append(node.value)
    if not values:
        ends_normally = not function.returns and not isinstance(function.body[-1], ast.Raise)
        return type(None) if ends_normally else None
    kinds = {type(None) if value is None else instance_type(value, module, depth) for value in values}
    return kinds.pop() if len(kinds) == 1 else None


def instance_owner(expr, module):
    """The class from this file of the instance an expression gives, and True if it is a `super()` proxy."""
    if is_builtin_call(expr, module, "super"):
        if len(expr.args) == 2:
            return class_of(expr.args[0], module), True
        method = scope_of(expr)
        if not expr.args and isinstance(method, FUNCTIONS) and isinstance(method.parent, ast.ClassDef):
            return method.parent, True
        return None, True
    cls = instance_type(expr, module)
    return (cls if isinstance(cls, ast.ClassDef) else None), False


def class_of(expr, module):
    """The class from this file that an expression names, including `cls` in a classmethod and `type(self)`."""
    if is_builtin_call(expr, module, "type") and len(expr.args) == 1:
        cls = instance_type(expr.args[0], module)
        return cls if isinstance(cls, ast.ClassDef) else None
    value = resolve(expr, module)
    if isinstance(value, ast.arg):
        function = value.parent.parent
        decorators = [ast.unparse(decorator) for decorator in getattr(function, "decorator_list", ())]
        in_class = isinstance(function.parent, ast.ClassDef)
        if in_class and decorators == ["classmethod"] and function.args.args[:1] == [value]:
            value = function.parent
    return value if isinstance(value, ast.ClassDef) and is_plain_class(value, module) else None
