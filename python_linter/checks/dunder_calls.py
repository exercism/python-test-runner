# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/dunder_methods.py and pylint/constants.py. See NOTICE.

"""Direct calls to dunder methods that have a builtin, operator or keyword."""
import ast
import builtins

from ..astutils import DEFINITIONS, FUNCTIONS, ancestors, decorator_names, enclosing, is_method, walk_scope
from ..names import is_builtin_call, name_values, refers_to_builtin
from ..registry import on

ALTERNATIVES = {
    "__init__": "Instantiate class directly",
    "__del__": "Use del keyword",
    "__repr__": "Use repr built-in function",
    "__str__": "Use str built-in function",
    "__bytes__": "Use bytes built-in function",
    "__format__": "Use format built-in function, format string method, or f-string",
    "__lt__": "Use < operator",
    "__le__": "Use <= operator",
    "__eq__": "Use == operator",
    "__ne__": "Use != operator",
    "__gt__": "Use > operator",
    "__ge__": "Use >= operator",
    "__hash__": "Use hash built-in function",
    "__bool__": "Use bool built-in function",
    "__getattr__": "Access attribute directly or use getattr built-in function",
    "__getattribute__": "Access attribute directly or use getattr built-in function",
    "__setattr__": "Set attribute directly or use setattr built-in function",
    "__delattr__": "Use del keyword",
    "__dir__": "Use dir built-in function",
    "__get__": "Use get method",
    "__set__": "Use set method",
    "__delete__": "Use del keyword",
    "__instancecheck__": "Use isinstance built-in function",
    "__subclasscheck__": "Use issubclass built-in function",
    "__call__": "Invoke instance directly",
    "__len__": "Use len built-in function",
    "__length_hint__": "Use length_hint method",
    "__getitem__": "Access item via subscript",
    "__setitem__": "Set item via subscript",
    "__delitem__": "Use del keyword",
    "__iter__": "Use iter built-in function",
    "__next__": "Use next built-in function",
    "__reversed__": "Use reversed built-in function",
    "__contains__": "Use in keyword",
    "__add__": "Use + operator",
    "__sub__": "Use - operator",
    "__mul__": "Use * operator",
    "__matmul__": "Use @ operator",
    "__truediv__": "Use / operator",
    "__floordiv__": "Use // operator",
    "__mod__": "Use % operator",
    "__divmod__": "Use divmod built-in function",
    "__pow__": "Use ** operator or pow built-in function",
    "__lshift__": "Use << operator",
    "__rshift__": "Use >> operator",
    "__and__": "Use & operator",
    "__xor__": "Use ^ operator",
    "__or__": "Use | operator",
    "__radd__": "Use + operator",
    "__rsub__": "Use - operator",
    "__rmul__": "Use * operator",
    "__rmatmul__": "Use @ operator",
    "__rtruediv__": "Use / operator",
    "__rfloordiv__": "Use // operator",
    "__rmod__": "Use % operator",
    "__rdivmod__": "Use divmod built-in function",
    "__rpow__": "Use ** operator or pow built-in function",
    "__rlshift__": "Use << operator",
    "__rrshift__": "Use >> operator",
    "__rand__": "Use & operator",
    "__rxor__": "Use ^ operator",
    "__ror__": "Use | operator",
    "__iadd__": "Use += operator",
    "__isub__": "Use -= operator",
    "__imul__": "Use *= operator",
    "__imatmul__": "Use @= operator",
    "__itruediv__": "Use /= operator",
    "__ifloordiv__": "Use //= operator",
    "__imod__": "Use %= operator",
    "__ipow__": "Use **= operator",
    "__ilshift__": "Use <<= operator",
    "__irshift__": "Use >>= operator",
    "__iand__": "Use &= operator",
    "__ixor__": "Use ^= operator",
    "__ior__": "Use |= operator",
    "__neg__": "Multiply by -1 instead",
    "__pos__": "Multiply by +1 instead",
    "__abs__": "Use abs built-in function",
    "__invert__": "Use ~ operator",
    "__complex__": "Use complex built-in function",
    "__int__": "Use int built-in function",
    "__float__": "Use float built-in function",
    "__round__": "Use round built-in function",
    "__trunc__": "Use math.trunc function",
    "__floor__": "Use math.floor function",
    "__ceil__": "Use math.ceil function",
    "__enter__": "Invoke context manager directly",
    "__aenter__": "Invoke context manager directly",
    "__copy__": "Use copy.copy function",
    "__deepcopy__": "Use copy.deepcopy function",
    "__fspath__": "Use os.fspath function instead",
    "__aiter__": "Use aiter built-in function",
    "__anext__": "Use anext built-in function",
}

# These calls have no alternative that a lambda's single expression can hold.
LAMBDA_EXCEPTIONS = frozenset({
    "__init__", "__del__", "__delattr__", "__set__", "__delete__", "__setitem__", "__delitem__",
    "__iadd__", "__isub__", "__imul__", "__imatmul__", "__itruediv__", "__ifloordiv__", "__imod__",
    "__ipow__", "__ilshift__", "__irshift__", "__iand__", "__ixor__", "__ior__",
})
NOT_INSTANCES = (*DEFINITIONS, ast.Import, ast.ImportFrom)


@on(ast.Call)
def unnecessary_dunder_call(node, module):
    func = node.func
    if not isinstance(func, ast.Attribute) or func.attr not in ALTERNATIVES:
        return
    if in_dunder_method_or_lambda(node, func.attr) or is_super_call(func.value):
        return
    if is_class_or_module(func.value, module):
        return
    yield "unnecessary-dunder-call", node, (func.attr, ALTERNATIVES[func.attr])


def in_dunder_method_or_lambda(node, method):
    for ancestor in ancestors(node):
        if isinstance(ancestor, FUNCTIONS) and ancestor.name.startswith("__") and ancestor.name.endswith("__"):
            return True
        if isinstance(ancestor, ast.Lambda) and method in LAMBDA_EXCEPTIONS:
            return True
    return False


def is_super_call(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super"


def is_class_or_module(node, module):
    """True for a class, function, module or generator, which Pylint skips because they aren't instances."""
    if isinstance(node, ast.Attribute):
        return node.attr == "__class__" and is_instance(node.value)
    if isinstance(node, ast.Call):
        return (is_builtin_call(node, module, "type") and len(node.args) == 1) or is_generator_call(node, module)
    if not isinstance(node, ast.Name):
        return False
    if refers_to_builtin(node, module):
        return callable(builtins.__dict__.get(node.id))
    values = name_values(node, module)
    if not values:
        return False
    return all(isinstance(value, NOT_INSTANCES) or is_generator_call(value, module) for value in values)


def is_instance(node):
    """True for a literal, or the first parameter of a method, whose `__class__` astroid can infer."""
    if isinstance(node, (ast.Constant, ast.List, ast.Tuple, ast.Dict, ast.Set)):
        return True
    method = enclosing(node, *FUNCTIONS)
    return (isinstance(node, ast.Name) and is_method(method) and bool(method.args.args)
            and method.args.args[0].arg == node.id and "staticmethod" not in decorator_names(method))


def is_generator_call(node, module):
    """True for a call to a generator function defined in the file."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
        return False
    values = name_values(node.func, module)
    return bool(values) and len(values) == 1 and isinstance(values[0], FUNCTIONS) and any(
        isinstance(child, (ast.Yield, ast.YieldFrom)) for child in walk_scope(values[0]))
