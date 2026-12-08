# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py and pylint/checkers/utils.py. See NOTICE.

"""Functions that mix `return value` with bare or implicit returns, and a lone `return` at the end."""
import ast
from collections import Counter

from ..astutils import (
    FUNCTIONS, LOOPS, block_of, docstring_node, enclosing, exception_handlers, in_lambda_body, try_wrapper,
)
from ..classes.bases import class_ancestors, class_named
from ..classes.members import last_method
from ..config import NEVER_RETURNING_FUNCTIONS
from ..names import meaning, meanings, single_binding
from ..registry import on

# astroid reads these from typeshed, where they are annotated as never returning.
NEVER_RETURNING_LIBRARY_FUNCTIONS = frozenset({"typing.assert_never", "typing_extensions.assert_never"})
TERMINATING_FUNCTIONS = frozenset({
    "sys.exit", "posix._exit", "nt._exit", "builtins.exit", "builtins.quit", "unittest.case.TestCase.fail",
    *NEVER_RETURNING_LIBRARY_FUNCTIONS})
TEST_CASES = frozenset({"unittest.TestCase", "unittest.case.TestCase"})
NEVER_ANNOTATIONS = frozenset({"NoReturn", "Never"})
TRUTHY_DEFINITIONS = (ast.Lambda, *FUNCTIONS, ast.ClassDef)
CONTAINERS = (ast.List, ast.Tuple, ast.Set)


@on(ast.Module)
def return_statements(node, module):
    returns = returns_by_function(module)
    for function in module.of_type(ast.FunctionDef):
        yield from inconsistent_return_statements(function, returns.get(function, []), module)
        yield from useless_return(function, returns.get(function, []))


def inconsistent_return_statements(function, returns, module):
    explicit = [statement for statement in returns if statement.value is not None]
    if not explicit:
        return
    if len(explicit) == len(returns) and return_ended(function, module):
        return
    yield "inconsistent-return-statements", function, None


def useless_return(function, returns):
    if len(returns) != 1:
        return
    body = function.body[1:] if docstring_node(function) else function.body
    if not body:
        return
    last = body[-1]
    if isinstance(last, ast.Return) and len(body) == 1:
        return
    while isinstance(last, (ast.If, ast.Try, ast.ExceptHandler)):
        last = last_child(last)
    if isinstance(last, ast.Return) and (last.value is None or is_none(last.value)):
        yield "useless-return", function, None


def returns_by_function(module):
    """{function: [return statement]} for the functions that Pylint checks.

    Pylint files the returns under the function's name, so a nested function with the same name leaves the outer
    one with none. Async functions aren't checked.
    """
    found = {}
    for statement in module.of_type(ast.Return):
        function = enclosing(statement, *FUNCTIONS)
        if isinstance(function, ast.FunctionDef):
            found.setdefault(function, []).append(statement)
    names = Counter(function.name for function in module.of_type(ast.FunctionDef))
    for function in [function for function in found if names[function.name] > 1]:
        if any(isinstance(node, ast.FunctionDef) and node.name == function.name and node is not function
               for node in ast.walk(function)):
            del found[function]
    return found


def last_child(node):
    for field in ("finalbody", "orelse", "handlers", "body"):
        statements = getattr(node, field, None)
        if statements:
            return statements[-1]
    return None


def is_none(node):
    return isinstance(node, ast.Constant) and node.value is None


def return_ended(node, module):
    """True if every way through the node ends in a return, a raise, or a call that never returns."""
    if isinstance(node, ast.Return):
        return True
    if isinstance(node, ast.Call):
        return never_returns(node, module)
    if isinstance(node, ast.While):
        return (is_truthy(node.test) and not loop_exits_early(node)) or any_ended(node.orelse, module)
    if isinstance(node, ast.Raise):
        return raise_ended(node, module)
    if isinstance(node, ast.If):
        return if_ended(node, module)
    if isinstance(node, ast.Try):
        return (any_ended([*node.body, *node.orelse, *node.finalbody], module)
                and all(return_ended(handler, module) for handler in node.handlers))
    if isinstance(node, ast.Assert) and isinstance(node.test, ast.Constant) and (
            node.test.value is False or node.test.value == 0):
        return True
    return any_ended(ast.iter_child_nodes(node), module)


def any_ended(nodes, module):
    return any(return_ended(node, module) for node in nodes)


def if_ended(node, module):
    body_ends = any_ended((child for child in node.body if not isinstance(child, FUNCTIONS)), module)
    if not node.orelse:
        return has_return_in_siblings(node) and body_ends
    return body_ends and any_ended((child for child in node.orelse if not isinstance(child, FUNCTIONS)), module)


def has_return_in_siblings(node):
    block = block_of(node)
    index = next(index for index, statement in enumerate(block) if statement is node)
    return any(isinstance(statement, ast.Return) for statement in block[index + 1:])


def raise_ended(node, module):
    """A raise ends the function, unless a handler around it catches the exception and doesn't return."""
    if node.exc is None:
        return True
    if not isinstance(try_wrapper(node), ast.Try):
        return True
    name = raised_type_name(node.exc, module)
    if name is None:
        return False
    handlers = exception_handlers(node, name)
    return not handlers or any_ended(handlers, module)


def raised_type_name(exception, module):
    """The class name of what a raise raises, as astroid's `pytype` gives it. A class itself is a 'type'."""
    if isinstance(exception, ast.Call):
        resolved = meaning(exception.func, module)
        if isinstance(resolved, ast.ClassDef):
            return resolved.name
        if isinstance(resolved, str):
            return resolved.rsplit(".", 1)[-1]
        return None
    resolved = meaning(exception, module)
    if isinstance(resolved, ast.ClassDef) or (isinstance(resolved, str) and resolved.startswith("builtins.")):
        return "type"
    return None


def is_truthy(test):
    """astroid's bool_value for a `while` test. Anything it can't tell counts as false."""
    if isinstance(test, ast.Constant):
        return bool(test.value)
    if isinstance(test, CONTAINERS):
        return bool(test.elts)
    if isinstance(test, ast.Dict):
        return bool(test.keys)
    return isinstance(test, TRUTHY_DEFINITIONS)


def never_returns(call, module):
    function = call.func
    if not isinstance(function, (ast.Name, ast.Attribute)):
        return False
    for resolved in resolve_callable(function, module):
        if isinstance(resolved, str) and (resolved in NEVER_RETURNING_FUNCTIONS or (
                resolved in TERMINATING_FUNCTIONS and not in_lambda_body(call))):
            return True
        if isinstance(resolved, FUNCTIONS) and annotated_never(resolved):
            return True
    return False


def resolve_callable(function, module):
    """The qualified names and function definitions that a call may call."""
    if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
        class_node = instance_class(function.value, module)
        if class_node is not None:
            method = last_method(class_node, function.attr)
            if method is not None:
                return [method]
            if function.attr == "fail" and class_ancestors(class_node, module) & TEST_CASES:
                return ["unittest.case.TestCase.fail"]
            return []
    return meanings(function, module)


def instance_class(name, module):
    """The class of `self` in one of its methods, or the class a name refers to, if it is in the file."""
    binding = single_binding(name.id, name, module, last_definition_wins=True)
    if isinstance(binding, ast.arg):
        method = binding.parent.parent
        arguments = [*method.args.posonlyargs, *method.args.args]
        if (isinstance(method, FUNCTIONS) and isinstance(method.parent, ast.ClassDef) and arguments
                and arguments[0] is binding and not method.decorator_list):
            return method.parent
        return None
    return class_named(name, module)


def annotated_never(function):
    annotation = function.returns
    if isinstance(annotation, ast.Name):
        return annotation.id in NEVER_ANNOTATIONS
    if isinstance(annotation, ast.Attribute):
        return annotation.attr in NEVER_ANNOTATIONS
    return False


def loop_exits_early(loop):
    """True if a `break` can end this loop, as Pylint's return checks decide.

    A `break` in the loop's own `else` ends an outer loop, so it doesn't count here.
    """
    stack = [*loop.body, *loop.orelse]
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Break) and break_loop(node) is loop:
            return True
        if not isinstance(node, (*FUNCTIONS, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))
    return False


def break_loop(node):
    """The loop that a break leaves. A break in a loop's `else` leaves the loop around it."""
    parent = node.parent
    while parent is not None and (not isinstance(parent, LOOPS) or node in parent.orelse):
        node, parent = parent, parent.parent
    return parent
