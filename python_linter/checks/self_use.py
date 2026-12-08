# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/extensions/no_self_use.py and pylint/checkers/utils.py. See NOTICE.

"""Methods that never use their instance."""
import ast
import builtins
import inspect

from ..astutils import FUNCTIONS, frame_of, walk_scope
from ..classes.members import is_abstract, method_type
from ..dunder_methods import SPECIAL_METHODS
from ..names import meaning
from ..registry import on

PROPERTY_CLASSES = frozenset({"builtins.property", "functools.cached_property", "abc.abstractproperty"})
OVERLOAD_DECORATORS = frozenset({"typing.overload", "typing_extensions.overload"})
PROTOCOLS = frozenset({"typing.Protocol", "typing_extensions.Protocol"})


@on(*FUNCTIONS)
def no_self_use(node, module):
    cls = frame_of(node)
    if not isinstance(cls, ast.ClassDef) or node.name in SPECIAL_METHODS or method_type(node, module) != "method":
        return
    arguments = node.args.posonlyargs or node.args.args
    if not arguments or uses_name(node, arguments[0].arg):
        return
    decorators = [meaning(decorator, module) for decorator in node.decorator_list]
    if (is_abstract(node, decorators) or any(is_property_class(name, module) for name in decorators)
            or any(name in OVERLOAD_DECORATORS for name in decorators)
            or has_bare_super_call(node) or is_protocol(cls, module) or overrides_a_method(cls, node.name, module)):
        return
    yield "no-self-use", node, None


def uses_name(function, name):
    """True if the function reads the name, outside the methods of any class nested in it."""
    stack = list(ast.iter_child_nodes(function))
    while stack:
        node = stack.pop()
        if isinstance(node, ast.Name):
            if node.id == name and isinstance(node.ctx, ast.Load):
                return True
        elif isinstance(node, FUNCTIONS) and isinstance(frame_of(node), ast.ClassDef):
            continue
        stack.extend(ast.iter_child_nodes(node))
    return False


def is_property_class(name, module):
    """True for property, functools.cached_property, or a class in the file that subclasses one of them."""
    if isinstance(name, ast.ClassDef):
        return any(is_property_class(meaning(base, module), module) for base in name.bases)
    return name in PROPERTY_CLASSES


def has_bare_super_call(function):
    return any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super"
               and not node.args for node in ast.walk(function))


def is_protocol(cls, module):
    return any(meaning(base.value if isinstance(base, ast.Subscript) else base, module) in PROTOCOLS
               for base in cls.bases)


def overrides_a_method(cls, name, module, seen=None):
    """True if a base class other than object defines a method with this name."""
    seen = seen if seen is not None else {cls}
    for base in cls.bases:
        base = meaning(base.value if isinstance(base, ast.Subscript) else base, module)
        if isinstance(base, ast.ClassDef) and base not in seen:
            seen.add(base)
            if defines_method(base, name) or overrides_a_method(base, name, module, seen):
                return True
        elif isinstance(base, str) and base.startswith("builtins.") and builtin_defines_method(base[9:], name):
            return True
    return False


def defines_method(cls, name):
    return any(isinstance(node, FUNCTIONS) and node.name == name for node in walk_scope(cls))


def builtin_defines_method(class_name, name):
    cls = getattr(builtins, class_name, None)
    if not isinstance(cls, type):
        return False
    return any(inspect.isroutine(ancestor.__dict__.get(name)) for ancestor in cls.__mro__ if ancestor is not object)
