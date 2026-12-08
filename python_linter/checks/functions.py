# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/basic_checker.py and basic_error_checker.py. See NOTICE.

"""Function definitions: mutable defaults, duplicate parameters, returns in __init__, and needless lambdas."""
import ast

from ..astutils import FUNCTIONS, all_arguments, frame_of, scope_of
from ..names import assigned_value, local_bindings, qualified_name, reaching_bindings, refers_to_builtin, single_binding
from ..registry import on

MUTABLE_LITERALS = {ast.List: "builtins.list", ast.Dict: "builtins.dict", ast.Set: "builtins.set"}
MUTABLE_TYPES = {
    "builtins.set": "set()",
    "builtins.dict": "{}",
    "builtins.list": "[]",
    **{name: f"{name.split('.')[1]}()" for name in (
        "collections.deque", "collections.ChainMap", "collections.Counter", "collections.OrderedDict",
        "collections.defaultdict", "collections.UserDict", "collections.UserList",
    )},
}
NAMED_TUPLE = frozenset({"typing.NamedTuple"})
MAX_DEPTH = 5
REASSIGNMENTS = (ast.Name, ast.arg, ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.FunctionDef,
                 ast.AsyncFunctionDef, ast.ClassDef)


@on(ast.FunctionDef, ast.AsyncFunctionDef)
def dangerous_default_value(node, module):
    for default in [*node.args.defaults, *node.args.kw_defaults]:
        if default is not None:
            symbol = _mutable_default(default, node, module)
            if symbol:
                yield "dangerous-default-value", node, (symbol,)


@on(ast.ClassDef)
def dangerous_named_tuple_default(node, module):
    if not any(qualified_name(base, module) in NAMED_TUPLE for base in node.bases):
        return
    for child in node.body:
        if isinstance(child, ast.AnnAssign) and child.value is not None:
            symbol = _mutable_default(child.value, node, module)
            if symbol:
                yield "dangerous-default-value", child, (symbol,)


@on(ast.FunctionDef, ast.AsyncFunctionDef)
def duplicate_argument_name(node, module):
    seen = set()
    for argument in all_arguments(node):
        if argument.arg in seen:
            yield "duplicate-argument-name", argument, (argument.arg,)
        seen.add(argument.arg)


@on(ast.FunctionDef, ast.AsyncFunctionDef)
def return_in_init(node, module):
    if node.name != "__init__" or not isinstance(frame_of(node), ast.ClassDef):
        return
    returns, is_generator = _returns_and_yields(node)
    if not is_generator and any(not _is_none(item.value) for item in returns):
        yield "return-in-init", node, None


@on(ast.Lambda)
def unnecessary_lambda(node, module):
    arguments = node.args
    call = node.body
    if arguments.defaults or not isinstance(call, ast.Call):
        return
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Call):
        return
    if not _passes_same_variadics(arguments, call):
        return
    passed = _passed_positionals(arguments, call)
    if len(arguments.args) != len(passed):
        return
    if any(not isinstance(value, ast.Name) or value.id != argument.arg
           for argument, value in zip(arguments.args, passed)):
        return
    if any(_name_may_change(name, node, module) for name in ast.walk(call.func) if isinstance(name, ast.Name)):
        return
    yield "unnecessary-lambda", node, None


def _mutable_default(default, function, module):
    """The text that Pylint shows for a mutable default value, or None."""
    if type(default) in MUTABLE_LITERALS:
        return MUTABLE_TYPES[MUTABLE_LITERALS[type(default)]]
    if isinstance(default, ast.Call):
        found = _mutable_class(default.func, function, module)
        return f"{found[0]}()" if found else None
    if isinstance(default, ast.Name):
        bindings = reaching_bindings(default, module)
        value = assigned_value(bindings[0]) if len(bindings) == 1 else None
        if type(value) in MUTABLE_LITERALS:
            return f"{default.id} ({MUTABLE_LITERALS[type(value)]})"
        if isinstance(value, ast.Call):
            found = _mutable_class(value.func, function, module)
            return f"{default.id} ({found[1]})" if found else None
    return None


def _mutable_class(expression, where, module, depth=0):
    """(class name, mutable type it is or derives from) for a class that creates a mutable value, or None."""
    if isinstance(expression, ast.Name) and refers_to_builtin(expression, module):
        qname = f"builtins.{expression.id}"
        return (expression.id, qname) if qname in MUTABLE_TYPES else None
    qname = qualified_name(expression, module)
    if qname in MUTABLE_TYPES:
        return qname.rsplit(".", 1)[1], qname
    if not isinstance(expression, ast.Name) or depth > MAX_DEPTH:
        return None
    definition = single_binding(expression.id, where, module)
    if not isinstance(definition, ast.ClassDef):
        return None
    for base in definition.bases:
        found = _mutable_class(base, definition, module, depth + 1)
        if found:
            return definition.name, found[1]
    return None


def _passes_same_variadics(arguments, call):
    starred = [value for value in call.args if isinstance(value, ast.Starred)]
    if arguments.kwarg:
        if _has_other_variadic(call.keywords, arguments.kwarg.arg):
            return False
    elif call.keywords:
        return False
    if arguments.vararg:
        return not _has_other_variadic(starred, arguments.vararg.arg)
    return not starred


def _has_other_variadic(values, name):
    return not values or any(not isinstance(value.value, ast.Name) or value.value.id != name for value in values)


def _passed_positionals(arguments, call):
    """The call's positional arguments, leaving out `*rest` when `rest` is the lambda's own `*args`."""
    vararg = arguments.vararg.arg if arguments.vararg else None
    return [value for value in call.args
            if not isinstance(value, ast.Starred)
            or (isinstance(value.value, ast.Name) and value.value.id != vararg)]


def _name_may_change(name, lam, module):
    """True if the called name is one of the lambda's parameters, or is rebound or deleted after the lambda."""
    if _resolves_to_parameter(name, lam, module):
        return True
    scope = scope_of(lam)
    if any(isinstance(binding, REASSIGNMENTS) and binding.lineno > lam.lineno
           for binding in local_bindings(scope, module).get(name.id, ())):
        return True
    return any(isinstance(target, ast.Name) and target.id == name.id and target.lineno > lam.lineno
               and _inside(statement, scope)
               for statement in module.of_type(ast.Delete) for target in statement.targets)


def _resolves_to_parameter(name, lam, module):
    scope = scope_of(name)
    while scope is not lam:
        if name.id in local_bindings(scope, module):
            return False
        scope = scope_of(scope)
    return any(argument.arg == name.id for argument in all_arguments(lam))


def _inside(node, scope):
    while node is not None:
        if node is scope:
            return True
        node = node.parent
    return False


def _returns_and_yields(function):
    returns = []
    is_generator = False
    stack = list(function.body)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Return):
            returns.append(node)
        elif isinstance(node, (ast.Yield, ast.YieldFrom)):
            is_generator = True
        if not isinstance(node, (*FUNCTIONS, ast.ClassDef, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(node))
    return returns, is_generator


def _is_none(value):
    return value is None or (isinstance(value, ast.Constant) and value.value is None)
