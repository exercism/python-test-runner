# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/typecheck.py. See NOTICE.

"""Calls to values that aren't callable, calls with the wrong arguments, and results of functions with no return."""
import ast

from ..astutils import FUNCTIONS, all_arguments, raises_not_implemented, walk_scope
from ..classes.attributes import instance_attribute_values
from ..classes.members import ACCESSOR_DECORATORS, PROPERTY_DECORATORS, class_bindings, member_bindings
from ..config import KNOWN_SIDE_EFFECTS_ONLY_FUNCTIONS
from ..names import is_builtin_call, refers_to_builtin, resolve
from ..registry import on
from ..values.inference import infer
from ..values.instances import LITERAL_TYPES, class_of, instance_owner, instance_type, result_type

IMPLICIT_CLASSMETHODS = frozenset({"__new__", "__init_subclass__", "__class_getitem__"})
BUILTINS_IMPLICIT_RETURN_NONE = {
    dict: {"clear", "update"},
    list: {"append", "clear", "extend", "insert", "remove", "reverse", "sort"},
    set: {"add", "clear", "difference_update", "discard", "intersection_update", "remove",
          "symmetric_difference_update", "update"},
}
ISINSTANCE_PARAMETERS = ("'_obj'", "'__class_or_tuple'")


@on(ast.Call)
def not_callable(node, module):
    func = node.func
    if isinstance(func, ast.Attribute):
        reported = attribute_not_callable(func, module)
    else:
        reported = gives_non_callable(func, module)
    if reported and not guarded_against_none(node):
        yield "not-callable", node, ast.unparse(func)


@on(ast.Call)
def call_arguments(node, module):
    """Report too many or too few arguments, and arguments that look out of order."""
    if is_builtin_call(node, module, "isinstance"):
        yield from isinstance_arguments(node)
        return
    target = call_target(node, module)
    if target is None:
        return
    called, implicit, callable_name = target
    names = [arg.arg for arg in all_arguments(called)]
    site = call_site(node, module)
    if len(names) != len(set(names)) or site is None:
        return
    positional, keywords = site
    parameters = [*called.args.posonlyargs, *called.args.args]
    if arguments_out_of_order(called, parameters, positional, keywords):
        yield "arguments-out-of-order", node, ()
    assigned = [False] * len(parameters)
    for index in range(len(positional) + implicit):
        if index < len(parameters):
            assigned[index] = True
        elif called.args.vararg is None:
            yield "too-many-function-args", node, (callable_name,)
            break
    positions = {parameter.arg: index for index, parameter in enumerate(parameters)}
    positional_only = {parameter.arg for parameter in called.args.posonlyargs}
    for keyword in keywords:
        if keyword in positions and not (called.args.kwarg and keyword in positional_only):
            assigned[positions[keyword]] = True
    mandatory = len(parameters) - len(called.args.defaults)
    for parameter, given in zip(parameters[:mandatory], assigned):
        if not given:
            yield "no-value-for-parameter", node, (repr(parameter.arg), callable_name)


@on(ast.Assign)
def assignment_from_no_return(node, module):
    call = node.value
    if not isinstance(call, ast.Call):
        return
    if builtin_returns_none(call, module) or local_function_returns_nothing(call, module):
        name = call.func.attr if isinstance(call.func, ast.Attribute) else ast.unparse(call.func)
        suggestion = KNOWN_SIDE_EFFECTS_ONLY_FUNCTIONS.get(name)
        hint = f", did you mean to use '{suggestion}(...)' instead?" if suggestion else ""
        yield "assignment-from-no-return", node, (name, hint)


def gives_non_callable(expr, module):
    value = resolve(expr, module)
    if isinstance(value, (ast.Constant, *LITERAL_TYPES)):
        return True
    kind = instance_type(expr, module)
    if kind is None and isinstance(value, ast.Call):
        target = call_target(value, module)
        if target is not None and target[2] != "constructor" and isinstance(target[0], FUNCTIONS):
            kind = result_type(target[0], module)
    if isinstance(kind, type):
        return True
    return (isinstance(kind, ast.ClassDef) and member_bindings(kind, "__call__", module) == []
            and "__get__" not in class_bindings(kind, module))


def guarded_against_none(call):
    """True if the call sits in an `if` that compares the called value with None, as in `if f is not None: f()`."""
    func = ast.dump(call.func)
    node = call
    while not isinstance(node.parent, (ast.Module, *FUNCTIONS)):
        node = node.parent
        if isinstance(node, (ast.If, ast.IfExp, ast.While)):
            for compare in ast.walk(node.test):
                if (isinstance(compare, ast.Compare) and isinstance(compare.ops[0], (ast.Is, ast.IsNot))
                        and ast.dump(compare.left) == func):
                    return True
    return False


def attribute_not_callable(func, module):
    """True if the attribute is a value, or a property that returns a value, of a class from this file."""
    cls, inherited = instance_owner(func.value, module)
    if cls is None:
        return False
    members = member_bindings(cls, func.attr, module, inherited)
    instance_values = [] if inherited else instance_attribute_values(cls, func.attr, module)
    if members == []:
        return bool(instance_values) and all(gives_non_callable(value, module) for value in instance_values)
    if not isinstance(members, list) or len(members) != 1 or instance_values != []:
        return False
    kind, member, _ = members[0]
    if kind == "value":
        return gives_non_callable(member, module)
    return kind == "definition" and is_property(member, module) and property_not_callable(member, cls, module)


def is_property(definition, module):
    decorators = getattr(definition, "decorator_list", ())
    return len(decorators) == 1 and refers_to_builtin(decorators[0], module) and decorators[0].id == "property"


def property_not_callable(function, cls, module):
    returns = []
    for node in walk_scope(function):
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return False
        if isinstance(node, ast.Return):
            returns.append(node.value)
    return bool(returns) and all(value is not None and value_not_callable(value, cls, module) for value in returns)


def value_not_callable(value, cls, module):
    """True if a value returned by a property is a literal, or an attribute of `self` only ever set to literals."""
    if (isinstance(value, ast.Attribute) and instance_type(value.value, module) is cls
            and member_bindings(cls, value.attr, module) == []):
        values = instance_attribute_values(cls, value.attr, module)
        return (bool(values) and len({type(item) for item in values}) == 1
                and all(gives_non_callable(item, module) for item in values))
    return gives_non_callable(value, module)


def call_target(node, module):
    """The function a call runs, how many arguments it gets implicitly, and Pylint's name for its kind."""
    func = node.func
    if isinstance(func, ast.Attribute):
        return method_target(func, module)
    cls = class_of(func, module)
    if cls is not None:
        return constructor(cls, module)
    target = resolve(func, module)
    if isinstance(target, ast.Lambda):
        return target, 0, "lambda"
    if isinstance(target, FUNCTIONS) and not isinstance(target.parent, ast.ClassDef) and not is_accessor(target):
        return target, 0, "function"
    return None


def constructor(cls, module):
    new = member_bindings(cls, "__new__", module)
    if isinstance(new, list) and new:
        function = only_method(new)
    else:
        function = only_method(member_bindings(cls, "__init__", module))
    return (function, 1, "constructor") if function and not is_accessor(function) else None


def method_target(func, module):
    owner, inherited = instance_owner(func.value, module)
    on_instance = owner is not None
    if not on_instance:
        owner = None if inherited else class_of(func.value, module)
        if owner is None or func.attr in IMPLICIT_CLASSMETHODS:
            return None
    members = member_bindings(owner, func.attr, module, inherited)
    if not inherited and instance_attribute_values(owner, func.attr, module) != []:
        return None
    lambda_value = isinstance(members, list) and len(members) == 1 and isinstance(members[0][1], ast.Lambda)
    if lambda_value:
        return members[0][1], int(on_instance), "method" if on_instance else "unbound method"
    method = only_method(members)
    if method is None:
        return None
    decorators = [ast.unparse(decorator) for decorator in method.decorator_list]
    if "staticmethod" in decorators:
        return method, 0, "staticmethod"
    if "classmethod" in decorators:
        return method, 1, "classmethod"
    if is_accessor(method):
        return None
    if not on_instance:
        return method, 0, "unbound method"
    if method.name in IMPLICIT_CLASSMETHODS:
        return method, 0 if method.name == "__new__" else 1, "classmethod"
    return method, 1, "method"


def is_accessor(function):
    """True if a decorator turns the function into a property, so calling the name doesn't call the function."""
    for decorator in function.decorator_list:
        name = ast.unparse(decorator)
        if name in PROPERTY_DECORATORS or name.endswith(ACCESSOR_DECORATORS):
            return True
    return False


def only_method(members):
    """The function from the last definition of a class member, or None if anything else binds it."""
    if not isinstance(members, list) or not members or any(kind != "definition" for kind, _, _ in members):
        return None
    function = members[-1][1]
    return function if isinstance(function, FUNCTIONS) else None


def call_site(node, module):
    """The positional argument nodes and the keyword names and values, or None if an unpacking is unknown."""
    positional = []
    for arg in node.args:
        if not isinstance(arg, ast.Starred):
            positional.append(arg)
            continue
        elements = starred_elements(arg.value, module)
        if elements is None:
            return None
        positional.extend(elements)
    keywords = {}
    for keyword in node.keywords:
        if keyword.arg is not None:
            keywords[keyword.arg] = keyword.value
            continue
        if not isinstance(keyword.value, ast.Dict):
            return None
        for key, value in zip(keyword.value.keys, keyword.value.values):
            if not (isinstance(key, ast.Constant) and isinstance(key.value, str)) or key.value in keywords:
                return None
            keywords[key.value] = value
    return positional, keywords


def starred_elements(value, module):
    """The elements of a list or tuple literal that `*value` unpacks, as astroid infers it, or None.

    Pylint doesn't count on the empty tuple that astroid gives a `*args` parameter, which has no parent.
    """
    inferred = infer(value, module)
    literal = inferred.value if inferred is not None else None
    if isinstance(literal, (ast.List, ast.Tuple)) and getattr(literal, "parent", None) is not None:
        return literal.elts
    return None


def arguments_out_of_order(called, parameters, positional, keywords):
    names = [parameter.arg for parameter in parameters]
    if isinstance(called.parent, ast.ClassDef) and names and names[0] == "self":
        names = names[1:]
    arguments = [*positional, *keywords.values()]
    if not all(isinstance(argument, ast.Name) for argument in arguments):
        return False
    given = [argument.id for argument in positional]
    if {argument.id for argument in arguments} != set(names):
        return False
    return given != names[:len(given)]


def isinstance_arguments(node):
    if len(node.args) > 2:
        yield "too-many-function-args", node, ("function",)
    for parameter in ISINSTANCE_PARAMETERS[len(node.args):]:
        yield "no-value-for-parameter", node, (parameter, "function")


def builtin_returns_none(call, module):
    func = call.func
    if not isinstance(func, ast.Attribute):
        return False
    if isinstance(resolve(func.value, module), (ast.ListComp, ast.SetComp, ast.DictComp)):
        return False
    return func.attr in BUILTINS_IMPLICIT_RETURN_NONE.get(instance_type(func.value, module), ())


def local_function_returns_nothing(call, module):
    target = call_target(call, module)
    if target is None or target[2] == "constructor" or not isinstance(target[0], FUNCTIONS):
        return False
    function = target[0]
    if isinstance(function, ast.AsyncFunctionDef) or function.decorator_list or raises_not_implemented(function):
        return False
    returns = False
    for node in walk_scope(function):
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            return False
        returns = returns or isinstance(node, ast.Return)
    return not returns and not isinstance(function.body[-1], ast.Raise)
