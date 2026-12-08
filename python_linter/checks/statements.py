# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/basic_checker.py. See NOTICE.

"""Statements that have no effect, and variables assigned to themselves."""
import ast
import builtins

from ..astutils import DEFINITIONS, docstring_node, previous_sibling, scope_of
from ..classes.members import attribute_member
from ..names import refers_to_builtin, single_binding
from ..registry import on

ATTRIBUTE_DOCSTRING_TARGETS = (ast.Assign, ast.AnnAssign, ast.TypeAlias)
SKIPPED_EXPRESSIONS = (ast.Yield, ast.YieldFrom, ast.Await, ast.NamedExpr)
BUILTIN_EXCEPTIONS = frozenset(
    name for name in dir(builtins)
    if isinstance(getattr(builtins, name), type) and issubclass(getattr(builtins, name), BaseException)
)


@on(ast.Expr)
def pointless_statement(node, module):
    value = node.value
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        if not _is_docstring(node) and not _is_attribute_docstring(node):
            yield "pointless-string-statement", node, None
    elif isinstance(value, ast.Call):
        if _creates_exception(value, module):
            yield "pointless-exception-statement", node, None
    elif not (isinstance(value, SKIPPED_EXPRESSIONS) or _only_statement_of_try(node)
              or (isinstance(value, ast.Constant) and value.value is Ellipsis)):
        if any(isinstance(child, ast.Call) for child in ast.walk(value)):
            yield "expression-not-assigned", node, (ast.unparse(value),)
        else:
            yield "pointless-statement", node, None


@on(ast.Assign)
def self_assigning_variable(node, module):
    targets = node.targets
    if isinstance(targets[0], ast.Tuple):
        if len(targets) != 1 or len(targets[0].elts) == 1:
            return
        targets = targets[0].elts
    if isinstance(node.value, ast.Name):
        if len(targets) != 1:
            return
        values = [node.value]
    elif isinstance(node.value, ast.Tuple):
        values = node.value.elts
        if len(targets) != len(values) or len(values) == 1:
            return
    else:
        return
    if isinstance(scope_of(node), ast.ClassDef):
        return
    for target, value in zip(targets, values):
        if isinstance(target, ast.Name) and isinstance(value, ast.Name) and target.id == value.id:
            yield "self-assigning-variable", target, (target.id,)


def _is_docstring(statement):
    parent = statement.parent
    return isinstance(parent, (ast.Module, *DEFINITIONS)) and docstring_node(parent) is statement.value


def _is_attribute_docstring(statement):
    """True for a PEP 257 attribute docstring: a string right after an assignment in a module, class or __init__."""
    scope = scope_of(statement)
    if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)) and scope.name != "__init__":
        return False
    if not isinstance(scope, (ast.Module, *DEFINITIONS)):
        return False
    return isinstance(previous_sibling(statement), ATTRIBUTE_DOCSTRING_TARGETS)


def _only_statement_of_try(statement):
    parent = statement.parent
    return isinstance(parent, (ast.Try, ast.TryStar)) and len(parent.body) == 1 and parent.body[0] is statement


def _creates_exception(call, module):
    function = call.func
    if isinstance(function, ast.Name):
        return function.id[:1].isupper() and _is_exception_class(function, module)
    if isinstance(function, ast.Attribute) and function.attr[:1].isupper():
        found = attribute_member(function, module)
        return found is not None and isinstance(found[1], ast.ClassDef) and _derives_from_exception(found[1], module)
    return False


def _is_exception_class(name, module):
    """True if a Name refers to a builtin exception, or to a class in the file that derives from one."""
    if refers_to_builtin(name, module):
        return name.id in BUILTIN_EXCEPTIONS
    definition = single_binding(name.id, name, module)
    return isinstance(definition, ast.ClassDef) and _derives_from_exception(definition, module)


def _derives_from_exception(klass, module, seen=()):
    for base in klass.bases:
        if not isinstance(base, ast.Name) or klass in seen:
            continue
        if refers_to_builtin(base, module):
            if base.id in BUILTIN_EXCEPTIONS:
                return True
            continue
        definition = single_binding(base.id, klass, module)
        if isinstance(definition, ast.ClassDef) and _derives_from_exception(definition, module, (*seen, klass)):
            return True
    return False
