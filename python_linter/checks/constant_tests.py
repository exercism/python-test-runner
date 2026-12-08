# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/basic_checker.py. See NOTICE.

"""Conditions that are always true, such as a function used without calling it."""
import ast
import builtins
import sys
import types

from ..astutils import FUNCTIONS
from ..classes.members import attribute_member
from ..names import assigned_value, refers_to_builtin, single_binding
from ..registry import on

CONSTANT_TESTS = (ast.Constant, ast.Dict, ast.Tuple, ast.Set, ast.List, ast.GeneratorExp, ast.Lambda)
COMPUTED_TESTS = (ast.Call, ast.BinOp, ast.BoolOp, ast.UnaryOp, ast.Subscript)
BUILTIN_CALLABLES = frozenset(
    name for name in dir(builtins)
    if isinstance(getattr(builtins, name), (type, types.BuiltinFunctionType)) and not name.startswith("_")
)
LITERAL_TYPES = {ast.List: list, ast.Dict: dict, ast.Set: set, ast.Tuple: tuple}
SAFE_DECORATORS = frozenset({"staticmethod", "classmethod"})
MAX_DEPTH = 3


@on(ast.If, ast.IfExp)
def constant_test(node, module):
    yield from _check_test(node, node.test, module)


@on(ast.comprehension)
def constant_comprehension_test(node, module):
    for test in node.ifs:
        yield from _check_test(test, test, module)


def _check_test(node, test, module):
    if isinstance(test, CONSTANT_TESTS):
        yield "using-constant-test", test, None
        return
    if isinstance(test, ast.Call):
        if _returns_only_generators(test, module):
            yield "using-constant-test", node, None
        return
    if isinstance(test, COMPUTED_TESTS):
        return
    kind = _always_true_kind(test, module)
    if kind == "function":
        yield "missing-parentheses-for-call-in-test", test, None
    if kind:
        yield "using-constant-test", (node if _holds_generator_call(test, module) else test), None


def _holds_generator_call(test, module):
    """True for a name assigned from a call that returns only generators. Pylint then points at the whole `if`."""
    if not isinstance(test, ast.Name):
        return False
    value = assigned_value(single_binding(test.id, test, module))
    return isinstance(value, ast.Call) and _returns_only_generators(value, module)


def _always_true_kind(test, module, depth=0):
    """'function' for a function or lambda, 'object' for another value that is always true, else None."""
    if isinstance(test, ast.Lambda):
        return "function"
    if isinstance(test, ast.GeneratorExp):
        return "object"
    if isinstance(test, ast.Call):
        return "object" if _creates_generator(test, module) else None
    if isinstance(test, ast.Attribute):
        return _member_kind(test, module)
    if not isinstance(test, ast.Name) or depth > MAX_DEPTH:
        return None
    if refers_to_builtin(test, module):
        return "object" if test.id in BUILTIN_CALLABLES else None
    binding = single_binding(test.id, test, module)
    if isinstance(binding, FUNCTIONS):
        return None if _decorators_may_change_type(binding, module) else "function"
    if isinstance(binding, ast.ClassDef):
        return "object"
    if isinstance(binding, ast.alias) and isinstance(binding.parent, ast.Import):
        return "object" if binding.name.split(".")[0] in sys.stdlib_module_names else None
    value = assigned_value(binding)
    return _always_true_kind(value, module, depth + 1) if value is not None else None


def _member_kind(attribute, module):
    """The kind of `receiver.name` for a method or nested class of a class in the file."""
    if _is_builtin_method(attribute, module):
        return "object"
    found = attribute_member(attribute, module)
    if found is None:
        return None
    _, member, _ = found
    if isinstance(member, ast.ClassDef):
        return "object"
    if not isinstance(member, FUNCTIONS) or _decorators_may_change_type(member, module):
        return None
    decorators = [decorator.id for decorator in member.decorator_list if isinstance(decorator, ast.Name)]
    return "function" if "staticmethod" in decorators else "object"


def _is_builtin_method(attribute, module):
    """True for a method of a literal, such as `"abc".isdigit`, or of a name assigned a literal."""
    receiver = attribute.value
    if isinstance(receiver, ast.Name):
        receiver = assigned_value(single_binding(receiver.id, receiver, module))
    literal_type = LITERAL_TYPES.get(type(receiver))
    if isinstance(receiver, ast.Constant):
        literal_type = type(receiver.value)
    method = getattr(literal_type, attribute.attr, None) if literal_type else None
    return callable(method) and not isinstance(method, type)


def _decorators_may_change_type(function, module):
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Name):
            if refers_to_builtin(decorator, module) and decorator.id in SAFE_DECORATORS:
                continue
            if isinstance(single_binding(decorator.id, function, module), FUNCTIONS):
                continue
        return True
    return False


def _creates_generator(call, module):
    function = _called_function(call, module)
    return function is not None and (_is_generator(function) or _returns_only_generators(call, module))


def _returns_only_generators(call, module):
    function = _called_function(call, module)
    if function is None:
        return False
    returns = [node for node in _function_body(function) if isinstance(node, ast.Return)]
    return bool(returns) and all(isinstance(item.value, ast.GeneratorExp) for item in returns)


def _called_function(call, module):
    if not isinstance(call.func, ast.Name):
        return None
    function = single_binding(call.func.id, call, module)
    return function if isinstance(function, FUNCTIONS) else None


def _is_generator(function):
    return any(isinstance(node, (ast.Yield, ast.YieldFrom)) for node in _function_body(function))


def _function_body(function):
    """Every node in a function's body, without going into nested functions, classes or lambdas."""
    stack = list(function.body)
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (*FUNCTIONS, ast.ClassDef, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(node))
