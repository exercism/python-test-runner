# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/non_ascii_names.py. See NOTICE.

"""Names that contain a non-ASCII character."""
import ast

from ..astutils import DEFINITIONS, FUNCTIONS, enclosing
from ..classes.inferred import instance_attribute_in_ancestors, named_instance_attributes
from ..registry import on

FRAMES = (ast.Module, *DEFINITIONS, ast.Lambda)


@on(*FUNCTIONS)
def function_names(node, module):
    yield from check("Function", node.name, node)
    arguments = node.args
    for argument in (*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs):
        yield from check("Argument", argument.arg, argument)


@on(ast.Global)
def global_names(node, module):
    for name in node.names:
        yield from check("Constant", name, node)


@on(ast.ClassDef)
def class_names(node, module):
    yield from check("Class", node.name, node)
    for name, first in named_instance_attributes(node, module).items():
        if not instance_attribute_in_ancestors(node, name, module):
            yield from check("Attribute", name, first)


@on(ast.Call)
def keyword_names(node, module):
    for keyword in node.keywords:
        if keyword.arg is not None:
            yield from check("Argument", keyword.arg, keyword)


@on(ast.Name)
def assigned_names(node, module):
    if not isinstance(node.ctx, ast.Store):
        return
    statement = node.parent.parent if isinstance(node.parent, ast.withitem) else node.parent
    yield from check_bound(node.id, node, statement)


@on(ast.ExceptHandler, ast.MatchAs, ast.MatchStar)
def other_bound_names(node, module):
    if node.name:
        yield from check_bound(node.name, node, node)


@on(ast.Lambda)
def lambda_arguments(node, module):
    for argument in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
        yield from check("Variable", argument.arg, argument)


def check_bound(name, node, statement):
    """Pylint checks a name bound in a function only where a statement in the function's own body binds it."""
    frame = enclosing(node, *FRAMES)
    if isinstance(frame, FUNCTIONS):
        if any(item is statement for item in frame.body):
            yield from check("Variable", name, node)
    elif isinstance(frame, ast.ClassDef):
        yield from check("Attribute", name, node)
    else:
        yield from check("Variable", name, node)


def check(label, name, where):
    if not name.isascii():
        yield "non-ascii-name", where, (label, name)
