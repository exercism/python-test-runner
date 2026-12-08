# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/utils.py (safe_infer). See NOTICE.

"""What an expression evaluates to, as Pylint's safe_infer finds it, where the file's own syntax decides it."""
import ast
import builtins
import inspect
import operator
import re
from collections import namedtuple

from ..astutils import FUNCTIONS
from ..classes.members import find_method, instance_class
from ..module import per_file
from ..names import binding_scope, name_values, refers_to_builtin
from .calls import infer_call

Inferred = namedtuple("Inferred", "kind value")

LITERALS = {ast.List: "list", ast.Tuple: "tuple", ast.Dict: "dict", ast.Set: "set"}
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
          ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
          ast.LShift: operator.lshift, ast.RShift: operator.rshift, ast.BitOr: operator.or_,
          ast.BitAnd: operator.and_, ast.BitXor: operator.xor}
UNARY = {ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Invert: operator.invert, ast.Not: operator.not_}
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
           ast.Gt: operator.gt, ast.GtE: operator.ge, ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b}
CONVERSIONS = {ord("s"): str, ord("r"): repr, ord("a"): ascii}
MAX_SIZE = 10_000
MAX_DEPTH = 20
FORMAT_WIDTH = re.compile(r"\d{4,}")


def infer(node, module, depth=0, context=None):
    """An Inferred(kind, value) for the node, or None if the file alone doesn't decide it.

    Kinds: const (value is the Python value), list, tuple, dict, set, class (value is a ClassDef or a builtin type),
    union (a union of classes such as `int | str`), function (a FunctionDef or a builtin function), lambda,
    instance (value is the class), module.
    """
    if context is not None:
        return _infer(node, module, depth, context)
    found = _inferred(module)
    if node not in found:
        found[node] = _infer(node, module, depth, context)
    return found[node]


@per_file
def _inferred(module):
    """What infer gives each node outside any call's context."""
    return {}


def _infer(node, module, depth, context):
    if depth > MAX_DEPTH:
        return None
    depth += 1
    if isinstance(node, ast.Constant):
        return Inferred("const", node.value)
    kind = LITERALS.get(type(node))
    if kind:
        return Inferred(kind, node)
    if isinstance(node, ast.Lambda):
        return Inferred("lambda", node)
    if isinstance(node, ast.Name):
        return _infer_name(node, module, depth, context)
    if isinstance(node, ast.NamedExpr):
        return infer(node.value, module, depth, context)
    if isinstance(node, ast.JoinedStr):
        return _infer_fstring(node, module, depth, context)
    if isinstance(node, ast.UnaryOp):
        return _infer_unary(node, module, depth, context)
    if isinstance(node, ast.BinOp):
        return _infer_binary(node, module, depth, context)
    if isinstance(node, ast.BoolOp):
        return _infer_boolean(node, module, depth, context)
    if isinstance(node, ast.Compare):
        return _infer_compare(node, module, depth, context)
    if isinstance(node, ast.IfExp):
        return _infer_conditional(node, module, depth, context)
    if isinstance(node, ast.Subscript):
        return _infer_subscript(node, module, depth, context)
    if isinstance(node, ast.Call):
        return infer_call(node, module, depth, context)
    if isinstance(node, ast.Attribute):
        return _infer_method(node, module, depth, context)
    return None


def const_value(node, module, context=None):
    """(True, value) if the node is a known constant, else (False, None)."""
    inferred = infer(node, module, 0, context)
    if inferred and inferred.kind == "const":
        return True, inferred.value
    return False, None


def _infer_name(node, module, depth, context):
    if refers_to_builtin(node, module):
        value = getattr(builtins, node.id)
        if isinstance(value, type):
            return Inferred("class", value)
        if inspect.isbuiltin(value):
            return Inferred("function", value)
        return None
    values = name_values(node, module)
    if values is None:
        argument = _argument_in_context(node, module, context)
        if argument is not None:
            return infer(argument, module, depth, context)
        return _infer_instance_parameter(node, module)
    return same_type([_infer_binding(value, module, depth, context) for value in values])


def _infer_binding(value, module, depth, context):
    if isinstance(value, ast.ClassDef):
        return Inferred("class", value)
    if isinstance(value, FUNCTIONS):
        return Inferred("function", value)
    if isinstance(value, ast.Import):
        return Inferred("module", value)
    if isinstance(value, ast.expr):
        return infer(value, module, depth, context)
    return None


def same_type(results):
    """The first result if every result has the same Python type, the way Pylint's safe_infer decides."""
    if not results or results[0] is None:
        return None
    first = _python_type(results[0])
    return results[0] if all(result is not None and _python_type(result) == first for result in results) else None


def _python_type(result):
    if result.kind == "const":
        return type(result.value)
    if result.kind == "instance":
        return id(result.value)
    return result.kind


def _argument_in_context(node, module, context):
    """The argument a call passed for a parameter of the function being inferred, or its default."""
    scope, _ = binding_scope(node, module)
    if scope is None or not context or id(scope) not in context:
        return None
    return context[id(scope)].get(node.id)


def _infer_instance_parameter(node, module):
    """The instance that `self` stands for in a method of a class defined in the file."""
    cls = instance_class(node, module)
    return Inferred("instance", cls) if cls is not None else None


def _infer_method(node, module, depth, context):
    """A method looked up on an instance of a class defined in the file, such as `self.method`."""
    receiver = infer(node.value, module, depth, context)
    if not receiver or receiver.kind != "instance" or not isinstance(receiver.value, ast.ClassDef):
        return None
    definition = find_method(receiver.value, node.attr, module)
    if definition is None or definition.decorator_list:
        return None
    return Inferred("function", definition)


def _infer_fstring(node, module, depth, context):
    parts = []
    for part in node.values:
        if isinstance(part, ast.Constant):
            parts.append(part.value)
            continue
        inferred = infer(part.value, module, depth, context)
        spec = infer(part.format_spec, module, depth, context) if part.format_spec else Inferred("const", "")
        if not inferred or inferred.kind != "const" or not spec or FORMAT_WIDTH.search(spec.value):
            return None
        value = CONVERSIONS.get(part.conversion, lambda value: value)(inferred.value)
        formatted = apply_safely(format, value, spec.value)
        if formatted is None:
            return None
        parts.append(formatted.value)
    return Inferred("const", "".join(parts))


def _infer_unary(node, module, depth, context):
    operand = infer(node.operand, module, depth, context)
    if operand is None:
        return None
    if isinstance(node.op, ast.Not) and literal_length(operand) is not None:
        return Inferred("const", not literal_length(operand))
    if operand.kind != "const":
        return None
    return apply_safely(UNARY[type(node.op)], operand.value)


def _infer_binary(node, module, depth, context):
    left = infer(node.left, module, depth, context)
    right = infer(node.right, module, depth, context)
    if not left or not right:
        return None
    if left.kind == "const" and right.kind == "const":
        if _too_large(node.op, left.value, right.value):
            return None
        return apply_safely(BINARY.get(type(node.op)), left.value, right.value)
    if isinstance(node.op, ast.BitOr) and {left.kind, right.kind} <= {"class", "union"}:
        return Inferred("union", node)
    if isinstance(node.op, ast.Mod) and left.kind == "const" and isinstance(left.value, str) and not (
            FORMAT_WIDTH.search(left.value)):
        values = _constant_elements(right, module, depth, context)
        return apply_safely(operator.mod, left.value, tuple(values)) if values is not None else None
    if left.kind in ("list", "tuple") and (right.kind == left.kind or right.kind == "const"):
        return Inferred(left.kind, node)
    return None


def _constant_elements(inferred, module, depth, context):
    """The values of a tuple literal whose elements are all known constants, or None."""
    if inferred.kind != "tuple" or not isinstance(inferred.value, ast.Tuple):
        return None
    values = []
    for element in inferred.value.elts:
        found = infer(element, module, depth, context)
        if not found or found.kind != "const":
            return None
        values.append(found.value)
    return values


def literal_length(inferred):
    """The number of items in a list, tuple, set or dict literal, or None for anything else."""
    literal = inferred.value
    if isinstance(literal, (ast.List, ast.Tuple, ast.Set)):
        return len(literal.elts)
    if isinstance(literal, ast.Dict):
        return len(literal.keys)
    return None


def _infer_boolean(node, module, depth, context):
    values = [infer(value, module, depth, context) for value in node.values]
    if all(value and value.kind == "const" for value in values):
        is_or = isinstance(node.op, ast.Or)
        for value in values[:-1]:
            if bool(value.value) == is_or:
                return value
        return values[-1]
    return None


def _infer_compare(node, module, depth, context):
    """Astroid evaluates comparisons between constants and literals, except `is` and `is not`."""
    values = [_literal_value(operand, module, depth, context) for operand in (node.left, *node.comparators)]
    if not all(known for known, _ in values) or any(type(test) not in COMPARE for test in node.ops):
        return None
    result = True
    for test, (_, left), (_, right) in zip(node.ops, values, values[1:]):
        found = apply_safely(COMPARE[type(test)], left, right)
        if found is None:
            return None
        result = result and found.value
    return Inferred("const", result)


def _literal_value(node, module, depth, context):
    """(True, value) for a known constant or a literal container of constants, else (False, None)."""
    inferred = infer(node, module, depth, context)
    if inferred is None:
        return False, None
    if inferred.kind == "const":
        return True, inferred.value
    if isinstance(inferred.value, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        try:
            return True, ast.literal_eval(inferred.value)
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            return False, None
    return False, None


def _infer_conditional(node, module, depth, context):
    body = infer(node.body, module, depth, context)
    orelse = infer(node.orelse, module, depth, context)
    if body and orelse and body.kind == orelse.kind == "const" and type(body.value) is type(orelse.value):
        return body
    return None


def _infer_subscript(node, module, depth, context):
    container = infer(node.value, module, depth, context)
    index = infer(node.slice, module, depth, context)
    if not container or not index or index.kind != "const":
        return None
    index = index.value
    if container.kind == "const" and isinstance(container.value, (str, bytes)):
        return apply_safely(operator.getitem, container.value, index)
    if container.kind in ("list", "tuple") and isinstance(container.value, (ast.List, ast.Tuple)):
        elements = container.value.elts
        if isinstance(index, int) and not isinstance(index, bool) and -len(elements) <= index < len(elements):
            return infer(elements[index], module, depth, context)
    if container.kind == "dict" and isinstance(container.value, ast.Dict):
        for key, value in zip(container.value.keys, container.value.values):
            found, key_value = const_value(key, module, context) if key is not None else (False, None)
            if found and key_value == index:
                return infer(value, module, depth, context)
    return None


def apply_safely(function, *values):
    """Inferred const for function(*values), or None if there is no function or the call fails."""
    if function is None:
        return None
    try:
        return Inferred("const", function(*values))
    except Exception:
        return None


def _too_large(op, left, right):
    if isinstance(op, ast.Pow):
        return isinstance(right, (int, float)) and abs(right) > 100
    if isinstance(op, (ast.Mult, ast.LShift)):
        return any(isinstance(value, (int, float)) and abs(value) > MAX_SIZE for value in (left, right))
    return False
