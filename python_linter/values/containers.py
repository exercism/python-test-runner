# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from astroid's astroid/brain/brain_builtin_inference.py. See NOTICE.

"""The list, dict or set literal that astroid infers for an expression, including from list(), set() and dict() calls.

Astroid's brain rebuilds `list(x)`, `set(x)`, `dict(pairs)` and `dict.fromkeys(...)` as literals.
"""
import ast

from ..classes.attributes import attribute_values
from ..names import binding_entry, is_builtin_call, name_values, reaching_bindings, refers_to_builtin

LITERALS = (ast.List, ast.Dict, ast.Set)
SEQUENCE_LITERALS = (ast.List, ast.Tuple, ast.Set)
PAIR_KEYS = (ast.Tuple, ast.Constant, ast.Name)
REBUILT_CONTAINERS = {"list": ast.List, "set": ast.Set}
MAX_DEPTH = 8


def container(node, module, depth=0):
    """(literal type, identity) for the list, dict or set literal that astroid's safe_infer gives the node, or None.

    A container that astroid builds from a call is new, so the call stands for its identity.
    """
    if isinstance(node, LITERALS):
        return type(node), node
    if depth > MAX_DEPTH:
        return None
    if isinstance(node, ast.Call):
        return rebuilt_container(node, module, depth)
    if isinstance(node, ast.Name):
        values = name_values(node, module)
    elif isinstance(node, ast.Attribute):
        values = attribute_values(node, module)
    else:
        return None
    if not values:
        return None
    found = [container(value, module, depth + 1) if isinstance(value, ast.expr) else None for value in values]
    if any(item is None for item in found) or len({item[0] for item in found}) != 1:
        return None
    return found[0]


def rebuilt_container(call, module, depth):
    if rebuilt_dict(call, module):
        return ast.Dict, call
    func = call.func
    if not (isinstance(func, ast.Name) and func.id in REBUILT_CONTAINERS and refers_to_builtin(func, module)):
        return None
    klass = REBUILT_CONTAINERS[func.id]
    if not call.args and not call.keywords:
        return klass, call
    if len(call.args) != 1 or call.keywords or isinstance(call.args[0], ast.Starred):
        return None
    argument = first_value(call.args[0], module)
    if isinstance(argument, klass):
        return klass, argument
    if isinstance(argument, (*SEQUENCE_LITERALS, ast.Dict)) or (
            isinstance(argument, ast.Constant) and isinstance(argument.value, (str, bytes))):
        return klass, call
    inner = container(argument, module, depth + 1) if isinstance(argument, ast.Call) else None
    if inner is not None:
        return (klass, inner[1]) if inner[0] is klass else (klass, call)
    return None


def rebuilt_dict(node, module):
    """True for `dict.fromkeys(...)`, and for `dict(pairs)` where the first value of `pairs` is a literal of pairs."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr == "fromkeys":
        return isinstance(func.value, ast.Name) and func.value.id == "dict" and refers_to_builtin(func.value, module)
    if not is_builtin_call(node, module, "dict") or len(node.args) != 1 or node.keywords:
        return False
    return holds_pairs(first_value(node.args[0], module))


def first_value(node, module):
    """The node itself, or for a name the value of the first binding that astroid finds."""
    if not isinstance(node, ast.Name):
        return node
    found = reaching_bindings(node, module)
    entry = binding_entry(found[0]) if found else None
    return entry[1] if entry is not None and entry[0] == "value" else None


def holds_pairs(literal):
    if isinstance(literal, ast.Dict):
        return True
    return isinstance(literal, SEQUENCE_LITERALS) and all(
        isinstance(item, SEQUENCE_LITERALS) and len(item.elts) == 2 and isinstance(item.elts[0], PAIR_KEYS)
        for item in literal.elts)
