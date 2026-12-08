# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/recommendation_checker.py and pylint/checkers/utils.py.
# See NOTICE.

"""Recommendations for loops over sequences and dicts, and for str.split()."""
import ast

from ..astutils import FUNCTIONS, LOOPS, ancestors, rebound_in_loop, scope_of, source, subscripts_in, walk_scope
from ..names import name_values, refers_to_builtin, resolve
from ..registry import on
from ..values.containers import rebuilt_dict
from ..values.inference import infer
from ..values.kinds import constant_value, has_dict_method, infer_kind, keyword_argument

MEMBERSHIP_OPERATORS = (ast.In, ast.NotIn)
SET_OPERATORS = (ast.BitAnd, ast.BitOr, ast.BitXor)
MAX_DEPTH = 8


@on(ast.For)
def consider_using_enumerate(node, module):
    """Reports `for i in range(len(items))` when the body reads `items[i]`."""
    iterable = node.iter
    if not (calls_builtin(iterable, "range", module) and iterable.args) or len(iterable.args) > 2:
        return
    if len(iterable.args) == 2 and not (isinstance(iterable.args[0], ast.Constant) and iterable.args[0].value == 0):
        return
    length = iterable.args[-1]
    if not (calls_builtin(length, "len", module) and len(length.args) == 1):
        return
    sequence = length.args[0]
    if not isinstance(sequence, (ast.Name, ast.Attribute)):
        return
    scope = scope_of(node)
    if (isinstance(sequence, ast.Name) and sequence.id == "self" and getattr(scope, "name", None) == "__iter__"
            or not isinstance(node.target, ast.Name)):
        return
    for subscript in subscripts_in(node.body):
        if not (isinstance(subscript.value, type(sequence)) and isinstance(subscript.slice, ast.Name)
                and subscript.slice.id == node.target.id and scope_of(subscript.value) is scope):
            continue
        if isinstance(sequence, ast.Name) and subscript.value.id == sequence.id or (
                isinstance(sequence, ast.Attribute) and subscript.value.attr == sequence.attr):
            yield "consider-using-enumerate", node, None
            return


def calls_builtin(node, name, module):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == name
            and refers_to_builtin(node.func, module))


@on(ast.Call)
def consider_iterating_dictionary(node, module):
    """Reports `d.keys()` used as the iterable of a loop or the container of an `in` test."""
    if not (isinstance(node.func, ast.Attribute) and node.func.attr == "keys"):
        return
    parent = node.parent
    if isinstance(parent, ast.BinOp) and isinstance(parent.op, SET_OPERATORS):
        return
    if (isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)) or in_membership_container(node)) and (
            infers_as_dict(node.func.value, module)):
        yield "consider-iterating-dictionary", node, None


def in_membership_container(node):
    """True if the node is, or is inside, the right side of an `in` or `not in` in the nearest comparison."""
    child = node
    for ancestor in ancestors(node):
        if isinstance(ancestor, ast.Compare):
            return any(isinstance(operator, MEMBERSHIP_OPERATORS) and comparator is child
                       for operator, comparator in zip(ancestor.ops, ancestor.comparators))
        child = ancestor
    return False


@on(ast.For)
def consider_using_dict_items(node, module):
    """Reports `for key in d` when the body reads `d[key]`."""
    name = iterating_dictionary_name(node, module)
    if name is None or not isinstance(node.target, ast.Name):
        return
    for subscript in subscripts_in(node.body):
        if not (isinstance(subscript.value, (ast.Name, ast.Attribute)) and isinstance(subscript.slice, ast.Name)
                and subscript.slice.id == node.target.id and source(subscript.value) == name):
            continue
        if rebound_in_loop(subscript.slice, node):
            continue
        parent = subscript.parent
        if (isinstance(parent, ast.Assign) and any(target is subscript for target in parent.targets)
                or isinstance(parent, ast.AugAssign) and parent.target is subscript
                or isinstance(parent, ast.Delete)):
            return
        yield "consider-using-dict-items", node, None
        return


@on(ast.comprehension)
def consider_using_dict_items_in_comprehension(node, module):
    name = iterating_dictionary_name(node, module)
    if name is None or not isinstance(node.target, ast.Name):
        return
    for subscript in subscripts_in(ast.iter_child_nodes(node.parent)):
        if (isinstance(subscript.value, (ast.Name, ast.Attribute)) and isinstance(subscript.slice, ast.Name)
                and subscript.slice.id == node.target.id and source(subscript.value) == name):
            # Astroid gives a comprehension no line of its own, so Pylint reports the line of its target.
            yield "consider-using-dict-items", node.target.lineno, None
            return


def iterating_dictionary_name(node, module):
    """The source of the dict that a loop iterates over, through `.keys()` or directly, or None."""
    iterable = node.iter
    if isinstance(iterable, ast.Call) and isinstance(iterable.func, ast.Attribute) and iterable.func.attr == "keys":
        if not has_dict_method(iterable.func.value, "keys", module):
            return None
        return source(iterable).rpartition(".keys")[0]
    if isinstance(iterable, (ast.Name, ast.Attribute)) and infers_as_dict(iterable, module):
        return source(iterable)
    return None


def infers_as_dict(node, module, depth=0):
    """True if astroid infers a dict literal for the node, counting the dict() calls that its brain rebuilds."""
    if infer_kind(node, module) == "dict" or rebuilt_dict(node, module):
        return True
    if depth > MAX_DEPTH:
        return False
    if isinstance(node, ast.Name):
        values = name_values(node, module)
    elif isinstance(node, ast.Call):
        values = returned_values(resolve(node.func, module))
    else:
        return False
    return bool(values) and all(isinstance(value, ast.expr) and infers_as_dict(value, module, depth + 1)
                                for value in values)


def returned_values(function):
    """The values a plain function from the file returns, or None."""
    if not isinstance(function, FUNCTIONS) or function.decorator_list or isinstance(function.parent, ast.ClassDef):
        return None
    values = []
    for node in walk_scope(function):
        if isinstance(node, (ast.Yield, ast.YieldFrom, ast.Await)):
            return None
        if isinstance(node, ast.Return):
            values.append(node.value)
    return values


@on(ast.Call)
def use_maxsplit_arg(node, module):
    """Reports `text.split(sep)[0]` and `text.split(sep)[-1]`, which only need one split."""
    func = node.func
    if not (isinstance(func, ast.Attribute) and func.attr in ("split", "rsplit") and is_text(func.value, module)):
        return
    separator = node.args[0] if node.args else keyword_argument(node, "sep", module)
    if separator is None or len(node.args) > 1 or keyword_argument(node, "maxsplit", module) is not None:
        return
    parent = node.parent
    if not (isinstance(parent, ast.Subscript) and parent.value is node):
        return
    index = constant_value(parent.slice, module)
    if index is None or isinstance(parent.slice, ast.Name) and assigned_in_enclosing_loop(parent.slice, node):
        return
    if index in (-1, 0):
        method = "rsplit" if index == -1 else "split"
        replacement = f"{source(func.value)}.{method}({source(separator)}, maxsplit=1)[{index}]"
        yield "use-maxsplit-arg", node, (replacement,)


def is_text(node, module):
    if infer_kind(node, module) in ("str", "bytes"):
        return True
    inferred = infer(node, module)
    return inferred is not None and inferred.kind == "const" and isinstance(inferred.value, (str, bytes))


def assigned_in_enclosing_loop(name, call):
    """True if a loop around the call, in the same scope, assigns the index name."""
    scope = scope_of(call)
    for loop in walk_scope(scope):
        if isinstance(loop, LOOPS) and any(ancestor is loop for ancestor in ancestors(call)):
            if any(isinstance(node, ast.Name) and node.id == name.id and not isinstance(node.ctx, ast.Load)
                   for node in ast.walk(loop)):
                return True
    return False


@on(ast.For, ast.comprehension)
def use_sequence_for_iteration(node, module):
    if isinstance(node.iter, ast.Set) and not has_starred(node.iter):
        yield "use-sequence-for-iteration", node.iter, None


def has_starred(node):
    return any(isinstance(elt, ast.Starred) or isinstance(elt, ast.Set) and has_starred(elt) for elt in node.elts)
