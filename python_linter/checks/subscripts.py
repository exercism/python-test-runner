# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/typecheck.py and pylint/checkers/utils.py. See NOTICE.

"""Subscripts on values that can't be subscripted, and sequence indexes that aren't integers."""
import ast
import builtins

from ..astutils import FUNCTIONS, dotted_name, raises_not_implemented
from ..classes.bases import lineage
from ..classes.members import member_bindings
from ..names import refers_to_builtin, resolve
from ..registry import on
from ..values.constraints import RULED_OUT, infer_guarded
from ..values.inference import infer
from ..values.instances import instance_type

SEQUENCE_TYPES = frozenset({str, list, tuple, bytearray, range, bytes, memoryview})
ITEM_METHODS = {ast.Load: "__getitem__", ast.Store: "__setitem__", ast.Del: "__delitem__"}
NOT_AN_INDEX = (ast.List, ast.Tuple, ast.Dict, ast.Set, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
                ast.Lambda, ast.ClassDef, *FUNCTIONS)
COMPREHENSIONS_SUBSCRIPTABLE_BY_ASTROID = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
ABSTRACT_BASES = ("ABC", "Protocol")
DYNAMIC_GETATTR = ("__getattr__", "__getattribute__")


@on(ast.Subscript)
def invalid_sequence_index(node, module):
    method = ITEM_METHODS[type(node.ctx)]
    if is_sequence(node.value, method, module) and not_an_index(node.slice, module):
        yield "invalid-sequence-index", node, None


@on(ast.Subscript)
def unsubscriptable_object(node, module):
    value = node.value
    if not isinstance(node.ctx, ast.Load) or isinstance(value, (ast.ListComp, ast.DictComp)):
        return
    if isinstance(value, ast.SetComp) or (not subscriptable(value, node, module)
                                          and not inside_abstract_class(node, module)):
        yield "unsubscriptable-object", value, ast.unparse(value)


def is_sequence(expr, method, module):
    """True if the item method used by the subscript comes from a builtin sequence type."""
    kind = instance_type(expr, module)
    if isinstance(kind, ast.ClassDef):
        kind = member_bindings(kind, method, module)
    return isinstance(kind, type) and kind in SEQUENCE_TYPES and method in vars(kind)


def not_an_index(expr, module):
    if isinstance(expr, ast.Name) and refers_to_builtin(expr, module):
        return True
    if isinstance(resolve(expr, module), NOT_AN_INDEX):
        return True
    inferred = infer_guarded(expr, module) if isinstance(expr, ast.Name) else infer(expr, module)
    if inferred is RULED_OUT:
        return False
    if inferred is not None and inferred.kind == "const":
        return not isinstance(inferred.value, int)
    kind = instance_type(expr, module)
    if isinstance(kind, ast.ClassDef):
        return member_bindings(kind, "__index__", module) == []
    return isinstance(kind, type) and not (issubclass(kind, slice) or hasattr(kind, "__index__"))


def subscriptable(expr, node, module):
    """False only if the value surely has no __getitem__, judging from this file."""
    if isinstance(expr, ast.Name) and refers_to_builtin(expr, module):
        return builtin_subscriptable(getattr(builtins, expr.id))
    value = resolve(expr, module)
    if isinstance(value, (*FUNCTIONS, ast.Lambda)):
        return bool(getattr(value, "decorator_list", None))
    if isinstance(value, ast.ClassDef):
        return class_subscriptable(value, node, module)
    if isinstance(value, COMPREHENSIONS_SUBSCRIPTABLE_BY_ASTROID):
        return True
    if isinstance(expr, ast.Attribute) and is_builtin_method(expr, module):
        return False
    kind = instance_type(expr, module)
    if isinstance(kind, type):
        return hasattr(kind, "__getitem__")
    if isinstance(kind, ast.ClassDef):
        if any(member_bindings(kind, name, module) != [] for name in DYNAMIC_GETATTR):
            return True
        return member_bindings(kind, "__getitem__", module) != []
    return True


def is_builtin_method(attribute, module):
    """True for a method looked up on a value of a builtin type, such as `items.append`."""
    kind = instance_type(attribute.value, module)
    if not isinstance(kind, type):
        return False
    member = getattr(kind, attribute.attr, None)
    return callable(member) and not isinstance(member, type)


def builtin_subscriptable(value):
    if isinstance(value, type):
        return value is type or hasattr(value, "__class_getitem__")
    return not callable(value)


def class_subscriptable(cls, node, module):
    """True if the class itself can be subscripted, as in `list[int]`, or might be."""
    if cls.decorator_list or cls.keywords or cls.type_params or lineage(cls, module) is None:
        return True
    if member_bindings(cls, "__class_getitem__", module) != []:
        return True
    return postponed_annotations(module) and in_annotation(node)


def postponed_annotations(module):
    return any(node.module == "__future__" and any(alias.name == "annotations" for alias in node.names)
               for node in module.of_type(ast.ImportFrom))


def in_annotation(node):
    child, parent = node, node.parent
    while parent is not None:
        if isinstance(parent, (ast.arg, ast.AnnAssign)) and child is parent.annotation:
            return True
        if isinstance(parent, FUNCTIONS) and child is parent.returns:
            return True
        child, parent = parent, parent.parent
    return False


def inside_abstract_class(node, module):
    parent = node.parent
    while parent is not None:
        if isinstance(parent, ast.ClassDef) and (abstract_name(parent.name) or class_is_abstract(parent)):
            return True
        parent = parent.parent
    return False


def abstract_name(name):
    name = name.lower()
    return name.endswith("mixin") or name.startswith("abstract") or name.startswith("base") or name.endswith("base")


def class_is_abstract(cls):
    if cls.keywords:
        return True
    for base in cls.bases:
        name = dotted_name(base.value if isinstance(base, ast.Subscript) else base) or ""
        if name.endswith(ABSTRACT_BASES):
            return True
    for method in cls.body:
        if isinstance(method, FUNCTIONS) and (
                any("abstract" in ast.unparse(decorator) for decorator in method.decorator_list)
                or raises_not_implemented(method)):
            return True
    return False
