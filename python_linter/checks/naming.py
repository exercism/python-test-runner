# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/name_checker/checker.py and naming_style.py. See NOTICE.

"""Names that are disallowed or that don't follow the naming style for their kind."""
import ast
from functools import partial
from pathlib import Path

from ..astutils import DEFINITIONS, FUNCTIONS, enclosing, frame_of
from ..classes.inferred import (
    defined_in_ancestors, instance_attribute_in_ancestors, is_dataclass, is_enum, named_instance_attributes,
    overrides_method,
)
from ..config import BAD_NAME_PATTERNS, BAD_NAMES, GOOD_NAMES
from ..module import per_file
from ..names import qualified_name
from ..naming_styles import (HUMAN_READABLE, assignment_of, enum_member_names, is_class_variable_final, is_final,
                           is_property, is_type_alias_annotation, module_level_name_type, redefines_import,
                           style_hint)
from ..registry import on
from ..values.inference import infer

FRAMES = (ast.Module, *DEFINITIONS, ast.Lambda)
NOT_FIELDS = frozenset({"typing.ClassVar", "dataclasses.KW_ONLY"})
TYPE_PARAMETERS = {ast.TypeVar: "typevar", ast.ParamSpec: "paramspec", ast.TypeVarTuple: "typevartuple"}


@on(ast.Module)
def module_name(node, module):
    yield from check_name("module", module_name_of(module), 1)


def module_name_of(module):
    """The name Pylint gives the module: a package's name for its `__init__.py`, and the last dotted part."""
    if module.name == "__init__":
        return Path(module.filename).parent.name or module.name
    return module.name.split(".")[-1]


@on(ast.ClassDef)
def class_names(node, module):
    yield from check_name("class", node.name, node)
    for name, first in named_instance_attributes(node, module).items():
        if not instance_attribute_in_ancestors(node, name, module) and not is_final(first):
            yield from check_name("attr", name, first)


@on(*FUNCTIONS)
def function_names(node, module):
    frame = frame_of(node)
    if isinstance(frame, ast.ClassDef):
        if overrides_method(frame, node.name, module):
            return
        name_type = "attr" if is_property(node, module) else "method"
    else:
        name_type = "function"
    yield from check_name(name_type, node.name, node)
    for argument in node.args.args:
        yield from check_name("argument", argument.arg, argument)


@on(ast.Name)
def assigned_names(node, module):
    if not isinstance(node.ctx, ast.Store):
        return
    statement = assignment_of(node)
    if isinstance(statement, ast.comprehension):
        yield from check_name("inlinevar", node.id, node)
    elif isinstance(statement, ast.TypeAlias):
        yield from check_name("typealias", node.id, node)
    else:
        yield from check_bound_name(node.id, node, statement, module)


@on(ast.ExceptHandler, ast.MatchAs, ast.MatchStar)
def other_bound_names(node, module):
    if node.name:
        yield from check_bound_name(node.name, node, node, module)


@on(ast.TypeVar, ast.ParamSpec, ast.TypeVarTuple)
def type_parameter_names(node, module):
    yield from check_name(TYPE_PARAMETERS[type(node)], node.name, node)


def check_bound_name(name, node, statement, module):
    frame = enclosing(node, *FRAMES)
    if isinstance(frame, ast.Module):
        if isinstance(node, ast.Name):
            yield from check_module_level_name(node, statement, module)
    elif isinstance(frame, FUNCTIONS):
        if is_function_local(name, frame, module) and not redefines_import(node, name):
            if isinstance(statement, ast.AnnAssign) and is_type_alias_annotation(statement.annotation, module):
                yield from check_name("typealias", name, node)
                return
            exempt = partial(_infers_to_class, statement.value, module) if isinstance(statement, ast.Assign) else None
            yield from check_name("variable", name, node, exempt=exempt)
    elif isinstance(frame, ast.ClassDef) and not defined_in_ancestors(frame, name, module):
        yield from check_name(class_level_name_type(name, node, frame, module), name,
                              _class_level_place(node, statement, frame, module))


def _class_level_place(node, statement, frame, module):
    """Astroid rebuilds the fields of a dataclass, and the rebuilt names have no end."""
    if isinstance(statement, ast.AnnAssign) and is_dataclass(frame) and _is_field(statement.annotation, module):
        return node.lineno, node.col_offset
    return node


def _is_field(annotation, module):
    target = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    return qualified_name(target, module) not in NOT_FIELDS


def check_module_level_name(node, statement, module):
    found = module_level_name_type(node, statement, module)
    if found:
        name_type, name, disallowed_only = found
        yield from check_name(name_type, name, node, disallowed_only=disallowed_only)


def class_level_name_type(name, node, frame, module):
    if is_class_variable_final(node):
        return "class_const"
    if is_final(node):
        return "class_attribute" if is_dataclass(frame) else "class_const"
    if is_enum(frame, module) and name in enum_member_names(frame):
        return "class_const"
    return "class_attribute"


def is_function_local(name, function, module):
    """True if the name belongs to the function and isn't one of its parameters."""
    arguments = function.args
    parameters = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
    if any(parameter is not None and parameter.arg == name for parameter in parameters):
        return False
    return name not in global_names(module).get(function, ())


@per_file
def global_names(module):
    """For each function, the names that its `global` statements hand to the module."""
    found = {}
    for statement in module.of_type(ast.Global):
        found.setdefault(frame_of(statement), set()).update(statement.names)
    return found


def check_name(name_type, name, where, disallowed_only=False, exempt=None):
    """`exempt`, if given, is called only for a name that breaks the style. If it returns True, the name passes."""
    if name in GOOD_NAMES:
        return
    if name in BAD_NAMES or any(pattern.match(name) for pattern in BAD_NAME_PATTERNS):
        yield "disallowed-name", where, name
        return
    pattern, hint = style_hint(name_type)
    if not disallowed_only and not pattern.match(name) and not (exempt and exempt()):
        yield "invalid-name", where, (HUMAN_READABLE[name_type].capitalize(), name, hint)


def _infers_to_class(value, module):
    inferred = infer(value, module)
    return inferred is not None and inferred.kind == "class"
