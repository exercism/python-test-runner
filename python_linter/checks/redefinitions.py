# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/basic_error_checker.py. See NOTICE.

"""Functions, methods and classes defined again under a name that is already taken."""
import ast

from ..astutils import FUNCTIONS, dotted_name, frame_of
from ..config import DUMMY_VARIABLES
from ..lookup import are_exclusive
from ..names import assigned_value, local_bindings, qualified_name, scope_bindings
from ..registry import on

REDEFINABLE_METHODS = frozenset({"__module__"})
SINGLE_DISPATCH = frozenset({"functools.singledispatch", "singledispatch.singledispatch"})
SINGLE_DISPATCH_METHOD = frozenset({"functools.singledispatchmethod"})
FORWARD_REFERENCES = frozenset({"typing.ForwardRef", "annotationlib.ForwardRef"})


@on(ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
def function_redefined(node, module):
    if isinstance(node, FUNCTIONS) and (_redefined_by_decorator(node)
                                        or _registers_with(node, module, SINGLE_DISPATCH)):
        return
    frame = frame_of(node)
    definitions = [binding for binding in local_bindings(frame, module).get(node.name, ())
               if not isinstance(binding.parent, ast.AnnAssign)]
    first = next((binding for binding in definitions if not _is_overload_stub(binding)), node)
    if first is node or are_exclusive(node, first):
        return
    if isinstance(frame, ast.ClassDef) and node.name in REDEFINABLE_METHODS:
        return
    if _registers_with(node, module, SINGLE_DISPATCH_METHOD) or _is_overload_stub(node):
        return
    if _defined_on_condition(node) or _has_forward_reference(definitions, node, module):
        return
    if DUMMY_VARIABLES.match(node.name):
        return
    yield "function-redefined", node, (_kind(node, frame), _line(first))


def _redefined_by_decorator(function):
    """True for a property setter or deleter, such as `@name.setter`."""
    return any(isinstance(decorator, ast.Attribute) and isinstance(decorator.value, ast.Name)
               and decorator.value.id == function.name for decorator in function.decorator_list)


def _registers_with(function, module, dispatchers):
    """True for `@base.register` where `base` is a function in the file decorated with one of the dispatchers."""
    for decorator in function.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if not (isinstance(target, ast.Attribute) and target.attr == "register"
                and isinstance(target.value, ast.Name)):
            continue
        bindings = scope_bindings(target.value.id, function, module)
        base = next((item for item in bindings if isinstance(item, FUNCTIONS)), None)
        if base is not None:
            return any(qualified_name(_called(item), module) in dispatchers for item in base.decorator_list)
    return False


def _is_overload_stub(binding):
    if not isinstance(binding, FUNCTIONS):
        return False
    return any((dotted_name(_called(decorator)) or "").rsplit(".", 1)[-1] == "overload"
               for decorator in binding.decorator_list)


def _defined_on_condition(node):
    """True for a definition guarded by `if not name:` or `if name is None:`."""
    if not isinstance(node.parent, ast.If):
        return False
    test = node.parent.test
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return isinstance(test.operand, ast.Name) and test.operand.id == node.name
    return (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == node.name
            and len(test.ops) == 1 and isinstance(test.ops[0], ast.Is)
            and isinstance(test.comparators[0], ast.Constant) and test.comparators[0].value is None)


def _has_forward_reference(definitions, node, module):
    """True if the name was first given a `ForwardRef(...)` value, as in `Cls = ForwardRef("Cls")`."""
    for binding in definitions:
        if binding is node:
            return False
        value = assigned_value(binding)
        if isinstance(value, ast.Call) and qualified_name(value.func, module) in FORWARD_REFERENCES:
            return True
    return False


def _called(decorator):
    return decorator.func if isinstance(decorator, ast.Call) else decorator


def _kind(node, frame):
    if isinstance(node, ast.ClassDef):
        return "class"
    return "method" if isinstance(frame, ast.ClassDef) else "function"


def _line(binding):
    return binding.parent.lineno if isinstance(binding, ast.alias) else binding.lineno
