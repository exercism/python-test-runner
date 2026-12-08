# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Index lookups in loops over items() or enumerate() that repeat the loop's own variables."""
import ast

from ..astutils import rebound_in_loop, source, subscripts_in, walk_all
from ..registry import on
from ..values.kinds import constant_value, has_dict_method, keyword_argument

NESTED_LOOPS = (ast.For, ast.AsyncFor, ast.While)


@on(ast.For, ast.comprehension)
def unnecessary_dict_index_lookup(node, module):
    """Reports `d[key]` inside `for key, value in d.items()`, where `value` holds the same thing."""
    iterable = node.iter
    if not (isinstance(iterable, ast.Call) and isinstance(iterable.func, ast.Attribute)
            and iterable.func.attr == "items" and has_dict_method(iterable.func.value, "items", module)):
        return
    dict_name = source(iterable.func.value)
    is_loop = isinstance(node, ast.For)
    children = loop_children(node)
    held = [] if any(isinstance(item, NESTED_LOOPS) for item in walk_all(children)) else None
    target = node.target
    for subscript in subscripts_in(children):
        if not isinstance(subscript.value, (ast.Name, ast.Attribute)):
            continue
        if is_loop and is_assignment_target(subscript) or isinstance(subscript.parent, ast.Delete):
            return
        key = subscript.slice
        if isinstance(key, ast.Name):
            if not (isinstance(target, ast.Tuple) and len(target.elts) >= 2 and isinstance(target.elts[0], ast.Name)
                    and key.id == target.elts[0].id and dict_name == source(subscript.value)):
                continue
            if is_loop and rebound_in_loop(key, node):
                continue
            variable = source(target.elts[1])
        elif isinstance(key, ast.Subscript):
            if not (isinstance(target, ast.Name) and isinstance(key.value, ast.Name) and target.id == key.value.id
                    and dict_name == source(subscript.value)):
                continue
            if is_loop and rebound_in_loop(key.value, node):
                continue
            if constant_value(key.slice, module) != 0:
                continue
            variable = "1".join(source(key).rsplit("0", maxsplit=1))
        else:
            continue
        if held is None:
            yield "unnecessary-dict-index-lookup", subscript, (variable,)
        else:
            held.append((subscript, variable))
    for subscript, variable in held or ():
        yield "unnecessary-dict-index-lookup", subscript, (variable,)


@on(ast.For, ast.comprehension)
def unnecessary_list_index_lookup(node, module):
    """Reports `items[index]` inside `for index, item in enumerate(items)`, where `item` holds the same thing."""
    iterable = node.iter
    if not (isinstance(iterable, ast.Call) and isinstance(iterable.func, ast.Name) and iterable.func.id == "enumerate"):
        return
    sequence = iterable.args[0] if iterable.args else keyword_argument(iterable, "iterable", module)
    target = node.target
    if not (isinstance(sequence, ast.Name) and isinstance(target, ast.Tuple) and len(target.elts) >= 2
            and isinstance(target.elts[0], ast.Name) and isinstance(target.elts[1], ast.Name)):
        return
    if enumerate_has_start(iterable, module):
        return
    index_name, item_name = target.elts[0].id, target.elts[1].id
    is_loop = isinstance(node, ast.For)
    children = loop_children(node)
    nested_loops = any(isinstance(item, NESTED_LOOPS) for item in walk_all(children))
    has_ifs = any(isinstance(item, ast.If) for item in walk_all(children))
    held = []
    for subscript in subscripts_in(children):
        if is_loop and is_assignment_target(subscript) or isinstance(subscript.parent, ast.Delete):
            return
        index = subscript.slice
        if not (isinstance(index, ast.Name) and index.id == index_name and source(subscript.value) == sequence.id):
            continue
        if is_loop and (rebound_in_loop(index, node) or rebound_in_loop(index, node, item_name)):
            continue
        if nested_loops:
            held.append(subscript)
        elif not has_ifs:
            yield "unnecessary-list-index-lookup", subscript, (item_name,)
    for subscript in held:
        yield "unnecessary-list-index-lookup", subscript, (item_name,)


def enumerate_has_start(call, module):
    """True if enumerate() is given a start other than 0. A start that can't be read counts as none."""
    start = call.args[1] if len(call.args) > 1 else keyword_argument(call, "start", module)
    if start is None:
        return False
    if isinstance(start, ast.UnaryOp) and isinstance(start.operand, ast.Constant):
        # Pylint reads the number and ignores the sign, so `-1` counts as a start of 1.
        value = start.operand.value
    else:
        value = constant_value(start, module)
    return value is not None and value != 0


def loop_children(node):
    """The parts of a loop that Pylint searches: a for loop's body, or every part of a comprehension."""
    return node.body if isinstance(node, ast.For) else list(ast.iter_child_nodes(node.parent))


def is_assignment_target(node):
    """True if the node is assigned to, alone or inside a tuple or list target."""
    parent = node.parent
    if isinstance(parent, ast.Assign):
        return any(target is node for target in parent.targets)
    if isinstance(parent, ast.AugAssign):
        return parent.target is node
    if isinstance(parent, (ast.Tuple, ast.List)):
        return is_assignment_target(parent)
    return False
