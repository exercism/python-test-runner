# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""The kind of value an expression holds, as a type name such as "str" or a class of the file."""
import ast

from ..astutils import FUNCTIONS, decorator_names, dotted_name, walk_scope
from ..classes.attributes import attribute_values
from ..classes.bases import class_named
from ..classes.members import find_method, instance_class
from ..names import binding_scope, is_parameter, name_values, refers_to_builtin

# Value kinds: a type name such as "str" or "list", "dict-instance" for a dict that astroid can't rebuild as a
# literal, or the ClassDef node for an instance of a class defined in the file.
CONSTRUCTOR_KINDS = {name: name for name in ("list", "tuple", "set", "frozenset", "str", "bytes", "int", "float",
                                              "bool", "complex", "range")}
STR_METHODS_RETURNING_STR = frozenset({
    "capitalize", "casefold", "center", "expandtabs", "format", "join", "ljust", "lower", "lstrip", "removeprefix",
    "removesuffix", "replace", "rjust", "rstrip", "strip", "swapcase", "title", "translate", "upper", "zfill"})
DICT_SUBCLASSES = frozenset({"defaultdict", "OrderedDict", "Counter"})
LITERAL_KINDS = {ast.Dict: "dict", ast.List: "list", ast.Tuple: "tuple", ast.Set: "set"}
COLLECTIONS_DICT_CALLS = frozenset(f"collections.{name}" for name in DICT_SUBCLASSES)
SLICEABLE_KINDS = frozenset({"str", "bytes", "list", "tuple"})
MAX_INFERENCE_DEPTH = 8


def infer_kind(node, module, depth=0):
    """The kind of value an expression holds, worked out from the file alone, or None if it isn't clear.

    Unlike instance_type in instances.py, an f-string or a comprehension has no kind here.
    """
    if depth > MAX_INFERENCE_DEPTH:
        return None
    if isinstance(node, ast.Constant):
        return type(node.value).__name__
    if type(node) in LITERAL_KINDS:
        return LITERAL_KINDS[type(node)]
    if isinstance(node, ast.Name):
        return instance_class(node, module) or _same_kind(name_values(node, module), module, depth)
    if isinstance(node, ast.Attribute):
        values = attribute_values(node, module)
        return _same_kind(values, module, depth) if values is not None else _property_kind(node, module, depth)
    if isinstance(node, ast.Call):
        return _call_kind(node, module, depth)
    if isinstance(node, ast.BinOp):
        return _binop_kind(node, module, depth)
    if isinstance(node, ast.Subscript):
        kind = infer_kind(node.value, module, depth + 1)
        return kind if kind == "str" or isinstance(node.slice, ast.Slice) and kind in SLICEABLE_KINDS else None
    return None


def _same_kind(values, module, depth):
    if not values:
        return None
    values = [element for value in values for element in _loop_values(value, module)]
    kinds = [infer_kind(value, module, depth + 1) if isinstance(value, ast.expr) else None for value in values]
    first = kinds[0]
    return first if first is not None and all(kind is first or kind == first for kind in kinds) else None


def _loop_values(value, module):
    """Like astroid, a loop variable takes each element of a literal it loops over. Other values stay as they are."""
    if not isinstance(value, ast.For):
        return [value]
    iterable = value.iter
    if isinstance(iterable, ast.Name):
        values = name_values(iterable, module)
        iterable = values[0] if values and len(values) == 1 else None
    if isinstance(iterable, ast.Constant) and isinstance(iterable.value, str):
        return [iterable]
    if isinstance(iterable, (ast.List, ast.Tuple, ast.Set)) and iterable.elts and not any(
            isinstance(element, ast.Starred) for element in iterable.elts):
        return iterable.elts
    return [None]


def _call_kind(node, module, depth):
    func = node.func
    if isinstance(func, ast.Attribute):
        receiver = infer_kind(func.value, module, depth + 1)
        if func.attr in STR_METHODS_RETURNING_STR and receiver == "str":
            return "str"
        cls = receiver if isinstance(receiver, ast.ClassDef) else class_named(func.value, module)
        if cls is not None:
            method = find_method(cls, func.attr, module)
            return _return_kind(method, module, depth) if isinstance(method, FUNCTIONS) else None
        if dotted_name(func) in COLLECTIONS_DICT_CALLS and _is_import(func.value, module):
            return "dict-instance"
        return None
    if not isinstance(func, ast.Name):
        return None
    if refers_to_builtin(func, module):
        if func.id == "dict":
            literal = not node.args or (len(node.args) == 1 and isinstance(node.args[0], ast.Dict))
            return "dict" if literal and all(keyword.arg for keyword in node.keywords) else "dict-instance"
        return CONSTRUCTOR_KINDS.get(func.id)
    definitions = name_values(func, module)
    if not definitions or len(definitions) != 1:
        return None
    definition = definitions[0]
    if isinstance(definition, ast.ClassDef):
        return definition
    if isinstance(definition, ast.ImportFrom) and definition.module == "collections" and any(
            alias.name in DICT_SUBCLASSES and (alias.asname or alias.name) == func.id for alias in definition.names):
        return "dict-instance"
    if isinstance(definition, FUNCTIONS):
        return _return_kind(definition, module, depth)
    return None


def _property_kind(node, module, depth):
    """The kind a property returns, for `instance.name` on an instance of a class defined in the file."""
    receiver = infer_kind(node.value, module, depth + 1)
    if not isinstance(receiver, ast.ClassDef):
        return None
    member = find_method(receiver, node.attr, module)
    if isinstance(member, FUNCTIONS) and "property" in decorator_names(member):
        return _return_kind(member, module, depth)
    return None


def _is_import(name, module):
    values = name_values(name, module)
    return bool(values) and all(isinstance(value, ast.Import) for value in values)


def _return_kind(function, module, depth):
    returns = []
    for node in walk_scope(function):
        if isinstance(node, (ast.Yield, ast.YieldFrom, ast.Await)):
            return None
        if isinstance(node, ast.Return):
            returns.append(node.value if node.value is not None else ast.Constant(None))
    return _same_kind(returns, module, depth) if returns else "NoneType"


def _binop_kind(node, module, depth):
    left = infer_kind(node.left, module, depth + 1)
    right = infer_kind(node.right, module, depth + 1)
    if isinstance(node.op, ast.Add) and left == right and left in ("str", "bytes", "list", "tuple"):
        return left
    if isinstance(node.op, ast.Mult) and {left, right} in ({"str", "int"}, {"list", "int"}, {"tuple", "int"}):
        return left if right == "int" else right
    if isinstance(node.op, ast.Mod) and left == "str":
        return "str"
    return None


def first_kind(node, module):
    """Like infer_kind, but a parameter with a default has the default's kind, the first value astroid infers."""
    if isinstance(node, ast.Name) and is_parameter(node, module):
        default = _parameter_default(binding_scope(node, module)[0], node.id)
        if default is not None:
            return infer_kind(default, module)
    return infer_kind(node, module)


def _parameter_default(function, identifier):
    arguments = function.args
    positional = [*arguments.posonlyargs, *arguments.args]
    pairs = [*zip(positional[len(positional) - len(arguments.defaults):], arguments.defaults),
             *zip(arguments.kwonlyargs, arguments.kw_defaults)]
    return next((default for argument, default in pairs if argument.arg == identifier), None)


def keyword_argument(call, name, module):
    """The value given for a keyword argument, directly or through `**` and a dict literal in the file, or None."""
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    for keyword in call.keywords:
        mapping = keyword.value if keyword.arg is None else None
        if isinstance(mapping, ast.Name):
            values = name_values(mapping, module)
            mapping = values[0] if values and len(values) == 1 else None
        if isinstance(mapping, ast.Dict):
            for key, value in zip(mapping.keys, mapping.values):
                if isinstance(key, ast.Constant) and key.value == name:
                    return value
    return None


def has_dict_method(receiver, name, module):
    """True if `receiver.name` is a method of a dict, or of an instance of a class in the file that defines it."""
    kind = infer_kind(receiver, module)
    if kind in ("dict", "dict-instance"):
        return True
    return isinstance(kind, ast.ClassDef) and find_method(kind, name, module) is not None


def constant_value(node, module):
    """The value of a constant, a negated constant, or a name with one such value, or None."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.operand, ast.Constant):
        try:
            return -node.operand.value if isinstance(node.op, ast.USub) else None
        except TypeError:
            return None
    if isinstance(node, ast.Name):
        values = name_values(node, module)
        if values and len(values) == 1:
            return constant_value(values[0], module)
    return None
