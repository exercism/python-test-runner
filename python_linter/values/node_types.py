# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/utils.py (node_type). See NOTICE.

"""The one value Pylint's node_type infers for an expression, where the file's own syntax decides it."""
import ast
import builtins

from ..astutils import FUNCTIONS
from ..classes.attributes import instance_attributes
from ..classes.members import instance_class
from ..names import reaching_bindings, refers_to_builtin
from .inference import BINARY, Inferred, apply_safely, const_value, infer

MAX_DEPTH = 8
# Astroid gives an instance for these builtins called with an argument it can't infer, and gives up on the rest.
INSTANCE_CALLS = frozenset({"list", "dict", "tuple", "set", "frozenset", "int", "float", "str"})
STR_INSTANCE = Inferred("instance", str)


def node_type(node, module):
    """The one value astroid infers for the node, leaving out None and values it can't infer, or None.

    Two values give None, even if they are equal, because astroid counts the nodes they come from.
    """
    values = _values(node, module, 0)
    if not values:
        return None
    values = [value for value in values if not (value.kind == "const" and value.value is None)]
    return values[0] if len(values) == 1 else None


def _values(node, module, depth):
    """The values astroid infers for the node: None if the file doesn't decide them, [] if astroid can't infer any."""
    if depth > MAX_DEPTH:
        return None
    depth += 1
    if isinstance(node, ast.Name) and not refers_to_builtin(node, module):
        return _name_values(node, module, depth)
    if isinstance(node, ast.Attribute):
        return _attribute_values(node, module, depth)
    inferred = infer(node, module)
    if inferred is not None:
        return [inferred]
    if isinstance(node, ast.Call):
        return _call_values(node, module, depth)
    if isinstance(node, ast.Subscript):
        return _subscript_values(node, module, depth)
    if isinstance(node, ast.BinOp):
        return _unknown_if_any(module, depth, node.left, node.right)
    if isinstance(node, ast.UnaryOp):
        return _unknown_if_any(module, depth, node.operand)
    return None


def _name_values(name, module, depth):
    bindings = reaching_bindings(name, module)
    if not bindings:
        return None
    values = []
    for binding in bindings:
        found = _parameter_values(name, binding, module, depth) if isinstance(binding, ast.arg) else (
            _binding_values(binding, module, depth))
        if found is None:
            return None
        values += found
    return values


def _parameter_values(name, argument, module, depth):
    inferred = infer(name, module)
    if inferred is not None:
        return [inferred]
    default = _default(argument)
    return _values(default, module, depth) if default is not None else []


def _default(argument):
    arguments = argument.parent
    positional = [*arguments.posonlyargs, *arguments.args]
    pairs = [*zip(positional[len(positional) - len(arguments.defaults):], arguments.defaults),
             *zip(arguments.kwonlyargs, arguments.kw_defaults)]
    return next((default for found, default in pairs if found is argument), None)


def _binding_values(binding, module, depth):
    if isinstance(binding, FUNCTIONS):
        return [Inferred("function", binding)]
    if isinstance(binding, ast.ClassDef):
        return [Inferred("class", binding)]
    if not isinstance(binding, ast.Name):
        return None
    parent = binding.parent
    if isinstance(parent, ast.Assign) and binding in parent.targets or (
            isinstance(parent, (ast.AnnAssign, ast.NamedExpr)) and parent.target is binding and parent.value):
        return _values(parent.value, module, depth)
    if isinstance(parent, ast.AugAssign):
        return _augmented_values(binding, module, depth)
    if isinstance(parent, ast.For) and parent.target is binding:
        return _loop_values(parent.iter, module, depth)
    if isinstance(parent, (ast.Tuple, ast.List)) and isinstance(parent.parent, ast.Assign):
        return _unknown_if_any(module, depth, parent.parent.value)
    return None


def _augmented_values(target, module, depth):
    """Astroid works out `name += value` from the name's earlier values, if it can infer them all."""
    statement = target.parent
    previous = _name_values(target, module, depth)
    added = _values(statement.value, module, depth)
    if previous is None or added is None:
        return None
    if not previous or not added:
        return []
    operation = BINARY.get(type(statement.op))
    results = []
    for left in previous:
        for right in added:
            if left.kind != "const" or right.kind != "const":
                return None
            result = apply_safely(operation, left.value, right.value)
            if result is None:
                return None
            results.append(result)
    return results


def _loop_values(iterable, module, depth):
    """Astroid takes each element of a list or tuple literal, and gives up on any other loop."""
    if isinstance(iterable, (ast.List, ast.Tuple)):
        if any(isinstance(element, ast.Starred) for element in iterable.elts):
            return None
        values = [_values(element, module, depth) for element in iterable.elts]
        return None if any(value is None for value in values) else [item for value in values for item in value]
    if isinstance(iterable, ast.Constant) and isinstance(iterable.value, str):
        return []
    if isinstance(iterable, ast.Call) and isinstance(iterable.func, ast.Name) and iterable.func.id == "range" and (
            refers_to_builtin(iterable.func, module)):
        return []
    return _unknown_if_any(module, depth, iterable)


def _attribute_values(node, module, depth):
    """For `self.name`, astroid gives the values assigned to it, and can't infer an augmented assignment."""
    cls = instance_class(node.value, module) if isinstance(node.value, ast.Name) else None
    stores = instance_attributes(cls, module).get(node.attr) if cls is not None else None
    if not stores:
        inferred = infer(node, module)
        return [inferred] if inferred is not None else _unknown_if_any(module, depth, node.value)
    values = []
    for store in stores:
        found = _stored_values(store, module, depth)
        if found is None:
            return None
        values += found
    return values


def _stored_values(store, module, depth):
    statement = store.parent
    if isinstance(statement, ast.AugAssign):
        return []
    if isinstance(statement, ast.Assign) and store in statement.targets or (
            isinstance(statement, ast.AnnAssign) and statement.value):
        return _values(statement.value, module, depth)
    return None


def _call_values(node, module, depth):
    func = node.func
    if isinstance(func, ast.Name) and refers_to_builtin(func, module):
        if func.id in INSTANCE_CALLS:
            return [Inferred("instance", getattr(builtins, func.id))]
        return _unknown_if_any(module, depth, *node.args)
    if isinstance(func, ast.Attribute):
        return _unknown_if_any(module, depth, func.value)
    return _unknown_if_any(module, depth, func)


def _subscript_values(node, module, depth):
    containers = _values(node.value, module, depth)
    if not containers:
        return containers
    known, index = _index(node.slice, module)
    results = []
    for container in containers:
        if container == STR_INSTANCE:
            results.append(STR_INSTANCE)
            continue
        if container.kind != "const" or not known:
            return None
        result = apply_safely(lambda value: value[index], container.value)
        if result is None:
            return None
        results.append(result)
    return results


def _index(node, module):
    """(True, index) for a constant index or a slice of constants, else (False, None)."""
    if not isinstance(node, ast.Slice):
        return const_value(node, module)
    bounds = [const_value(bound, module) if bound is not None else (True, None)
              for bound in (node.lower, node.upper, node.step)]
    if not all(known for known, _ in bounds):
        return False, None
    return True, slice(*(value for _, value in bounds))


def _unknown_if_any(module, depth, *nodes):
    """[] if astroid can't infer one of the nodes, which leaves it unable to infer the whole expression, else None."""
    return [] if any(_values(node, module, depth) == [] for node in nodes) else None
