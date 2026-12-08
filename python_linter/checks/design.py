# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/design_analysis.py. See NOTICE.

"""Size limits on functions and classes."""
import ast
import re

from ..astutils import FUNCTIONS, walk_scope
from ..classes.attributes import instance_attributes
from ..classes.bases import EMPTY_BASES, ENUM_BASES, TYPED_BASES, ancestors, class_type, runtime_class
from ..classes.members import method_type, own_methods
from ..config import (
    IGNORED_ARGUMENT_NAMES, MAX_ARGS, MAX_ATTRIBUTES, MAX_BOOL_EXPR, MAX_BRANCHES, MAX_POSITIONAL_ARGUMENTS,
    MIN_PUBLIC_METHODS,
)
from ..registry import on

SPECIAL_METHOD = re.compile(r"^_{2}[a-z]+_{2}$")
DATACLASS_DECORATORS = frozenset({"dataclass", "attrs"})
ATTRS_DECORATORS = frozenset({"define", "frozen"})


@on(*FUNCTIONS)
def too_many_arguments(node, module):
    arguments = node.args
    positional = [*arguments.posonlyargs, *arguments.args]
    if method_type(node, module) in ("method", "classmethod"):
        positional = positional[1:]
    if not positional and not arguments.kwonlyargs:
        return
    ignored_positional = sum(1 for argument in positional if IGNORED_ARGUMENT_NAMES.match(argument.arg))
    ignored_keyword = sum(1 for argument in arguments.kwonlyargs if IGNORED_ARGUMENT_NAMES.match(argument.arg))
    count = len(positional) + len(arguments.kwonlyargs) - ignored_positional - ignored_keyword
    if count > MAX_ARGS:
        yield "too-many-arguments", node, (count, MAX_ARGS)
    count = len(positional) - ignored_positional
    if count > MAX_POSITIONAL_ARGUMENTS:
        yield "too-many-positional-arguments", node, (count, MAX_POSITIONAL_ARGUMENTS)


@on(*FUNCTIONS)
def too_many_branches(node, module):
    branches = sum(_branches(child) for child in walk_scope(node))
    if branches > MAX_BRANCHES:
        yield "too-many-branches", node, (branches, MAX_BRANCHES)


@on(ast.If)
def too_many_boolean_expressions(node, module):
    if isinstance(node.test, ast.BoolOp):
        count = _count_boolean_expressions(node.test)
        if count > MAX_BOOL_EXPR:
            yield "too-many-boolean-expressions", node.test, (count, MAX_BOOL_EXPR)


@on(ast.ClassDef)
def too_many_instance_attributes(node, module):
    count = len(instance_attributes(node, module))
    if count > MAX_ATTRIBUTES:
        yield "too-many-instance-attributes", node, (count, MAX_ATTRIBUTES)


@on(ast.ClassDef)
def too_few_public_methods(node, module):
    if class_type(node, module) != "class" or _is_dataclass(node, module):
        return
    names = {name for name in own_methods(node, module) if not name.startswith("_")}
    for ancestor in ancestors(node, module):
        if isinstance(ancestor, ast.ClassDef):
            names.update(name for name in own_methods(ancestor, module) if not name.startswith("_"))
        elif ancestor in ENUM_BASES or ancestor in TYPED_BASES:
            return
        elif runtime_class(ancestor) is not None:
            cls = runtime_class(ancestor)
            names.update(name for name in dir(cls) if not name.startswith("_") and callable(getattr(cls, name)))
        elif ancestor not in EMPTY_BASES:
            return
    special = [name for name in own_methods(node, module) if SPECIAL_METHOD.search(name) and name != "__init__"]
    count = len(names) + len(special)
    if count < MIN_PUBLIC_METHODS:
        yield "too-few-public-methods", node, (count, MIN_PUBLIC_METHODS)


def _branches(node):
    """How many branches Pylint counts for a statement."""
    if isinstance(node, ast.If):
        return 2 if node.orelse and not (len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If)) else 1
    if isinstance(node, (ast.For, ast.While)):
        return 2 if node.orelse else 1
    if isinstance(node, ast.Try):
        return len(node.handlers) + bool(node.orelse) + bool(node.finalbody)
    if isinstance(node, ast.Match):
        return len(node.cases)
    return 0


def _count_boolean_expressions(operation):
    return sum(_count_boolean_expressions(value) if isinstance(value, ast.BoolOp) else 1
               for value in operation.values)


def _is_dataclass(node, module):
    """True for a class decorated with dataclass or attrs, as Pylint recognises them by name."""
    if not node.decorator_list:
        return False
    names = _module_names(module)
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call):
            decorator = decorator.func
        name = decorator.id if isinstance(decorator, ast.Name) else getattr(decorator, "attr", None)
        if name in DATACLASS_DECORATORS and (names & DATACLASS_DECORATORS or "dataclasses" in names):
            return True
        if name in ATTRS_DECORATORS and (names & ATTRS_DECORATORS or "attrs" in names):
            return True
    return False


def _module_names(module):
    names = set()
    for node in walk_scope(module.tree):
        if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
    return names
