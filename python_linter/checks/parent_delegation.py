# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/classes/class_checker.py. See NOTICE.

"""Methods that only call the same method of the parent class with the same arguments."""
import ast

from ..astutils import FUNCTIONS, all_arguments, docstring_node
from ..classes.bases import UNKNOWN, local_class, method_resolution_order, runtime_class
from ..classes.members import class_names, first_parameter, method_type, own_methods, owner_class
from ..names import refers_to_builtin
from ..registry import on


@on(*FUNCTIONS)
def useless_parent_delegation(node, module):
    klass = owner_class(node)
    if klass is None or node.decorator_list:
        return
    call = _delegated_call(node, klass, module)
    if call is None or (node.name == "__hash__" and "__eq__" in own_methods(klass, module)):
        return
    parent = _parent_method(node, klass, module)
    if parent is UNKNOWN or isinstance(parent, ast.AST) and not _same_contract(node, parent, module):
        return
    if _definition_matches_call(node.args, call):
        yield "useless-parent-delegation", node, (node.name,)


def _delegated_call(function, klass, module):
    """The call in a body of exactly `return super().name(...)`, or None."""
    body = function.body[1:] if docstring_node(function) else function.body
    if len(body) != 1 or not isinstance(body[0], (ast.Expr, ast.Return)):
        return None
    call = body[0].value
    if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
            and call.func.attr == function.name and _is_own_super(call.func.value, function, klass, module)):
        return None
    return call


def _is_own_super(expression, function, klass, module):
    """True for `super()` or `super(Klass, self)` in a regular method of Klass."""
    if not (isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name) and expression.func.id == "super"
            and refers_to_builtin(expression.func, module) and not expression.keywords):
        return False
    receiver = first_parameter(function)
    if receiver is None or method_type(function, module) != "method":
        return False
    arguments = expression.args
    if not arguments:
        return True
    return (len(arguments) == 2 and isinstance(arguments[0], ast.Name)
            and local_class(arguments[0].id, function, module) is klass
            and isinstance(arguments[1], ast.Name) and arguments[1].id == receiver)


def _parent_method(function, klass, module):
    """The first parent's definition of the method, or None.

    That is a node of this file, 'builtins.object' for a method of `object`, or UNKNOWN for a method that Pylint
    can't compare, such as one of a class outside the file.
    """
    for base in method_resolution_order(klass, module):
        if isinstance(base, ast.ClassDef):
            found = class_names(base, module).get(function.name)
            if found is not None:
                return found
            continue
        runtime = runtime_class(base)
        if runtime is None or not base.startswith("builtins."):
            return UNKNOWN
        if hasattr(runtime, function.name):
            owner = next(cls for cls in runtime.__mro__ if function.name in vars(cls))
            self_only = [argument.arg for argument in all_arguments(function)] == ["self"]
            return "builtins.object" if owner is object and self_only else UNKNOWN
    return None


def _same_contract(function, parent, module):
    """False if the override changes a default value, the annotations, the return type or variadics."""
    if not isinstance(parent, FUNCTIONS) or _different_defaults(parent, function, module):
        return False
    if parent.args.vararg and (not function.args.vararg or len(function.args.args) > len(parent.args.args)):
        return False
    ours, theirs = _annotations(function), _annotations(parent)
    if ours and theirs and ours != theirs:
        return False
    return function.returns is None or parent.returns is None or ast.unparse(parent.returns) == ast.unparse(
        function.returns)


def _annotations(function):
    arguments = function.args
    return [ast.unparse(argument.annotation) for argument in (*arguments.posonlyargs, *arguments.args)
            if argument.annotation is not None]


def _different_defaults(original, overridden, module):
    original_defaults, overridden_defaults = _defaults(original), _defaults(overridden)
    arguments = original.args
    for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
        first, second = original_defaults.get(argument.arg), overridden_defaults.get(argument.arg)
        if first is None and second is None:
            continue
        if first is None or second is None or not _same_default(first, second, original, overridden, module):
            return True
    return False


def _defaults(function):
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    found = dict(zip((argument.arg for argument in positional[len(positional) - len(arguments.defaults):]),
                     arguments.defaults))
    found.update((argument.arg, default) for argument, default in zip(arguments.kwonlyargs, arguments.kw_defaults)
                 if default is not None)
    return found


def _same_default(first, second, first_function, second_function, module):
    """Compare two default values the way Pylint does: constants by value, and empty containers."""
    if type(first) is not type(second):
        return False
    if isinstance(first, ast.Constant):
        return first.value == second.value and type(first.value) is type(second.value)
    if isinstance(first, (ast.Tuple, ast.List)):
        return not first.elts and not second.elts
    if isinstance(first, ast.Dict):
        return not first.keys and not second.keys
    if isinstance(first, ast.Name):
        return first.id == second.id and not any(first.id in class_names(function.parent, module)
                                                 for function in (first_function, second_function))
    return False


def _definition_matches_call(arguments, call):
    """True if the call passes each parameter on unchanged, in the same place."""
    positional = [argument.arg for argument in (*arguments.posonlyargs, *arguments.args) if argument.arg != "self"]
    keyword_only = [argument.arg for argument in arguments.kwonlyargs]
    starred_keywords = [keyword.value.id for keyword in call.keywords
                        if keyword.arg is None and isinstance(keyword.value, ast.Name)]
    keywords = {keyword.arg: keyword.value.id if isinstance(keyword.value, ast.Name) else None
                for keyword in call.keywords if keyword.arg is not None}
    starred = [argument.value.id for argument in call.args
               if isinstance(argument, ast.Starred) and isinstance(argument.value, ast.Name)]
    passed = [argument.id if isinstance(argument, ast.Name) else None for argument in call.args
              if not (isinstance(argument, ast.Starred) and isinstance(argument.value, ast.Name))]
    if (arguments.kwarg.arg not in starred_keywords) if arguments.kwarg else starred_keywords:
        return False
    if (arguments.vararg.arg not in starred) if arguments.vararg else starred:
        return False
    if any(keywords.get(name) != name for name in keyword_only) or positional != passed:
        return False
    return all(name in passed or name in keyword_only for name in keywords)
