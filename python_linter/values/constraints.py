# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from astroid's astroid/constraint.py and astroid/bases.py (_infer_stmts). See NOTICE.

"""What a name read evaluates to after astroid's constraints drop the values its guards rule out.

After `assert x is not None`, or inside `if x:`, astroid leaves out the values of `x` that fail the test.
"""
import ast
import builtins
from collections import namedtuple

from ..astutils import COMPREHENSIONS, LOOPS, ancestors, block_of
from ..names import binding_entry, reaching_bindings, refers_to_builtin
from .inference import Inferred, infer, same_type

Constraint = namedtuple("Constraint", "kind negate operand")

FRAMES = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
EXITS = (ast.Return, ast.Raise, ast.Continue, ast.Break)
LITERAL_TRUTH = {"list": "elts", "tuple": "elts", "set": "elts", "dict": "keys"}
# Astroid infers nothing it can use when the guards drop every value.
RULED_OUT = Inferred("ruled out", None)


def infer_guarded(name, module):
    """infer() for a Name read, leaving out the values that a guard around the read rules out.

    Gives RULED_OUT if the guards rule out every value.
    """
    guards = guards_of(name)
    if not guards:
        return infer(name, module)
    entries = [binding_entry(binding) + (binding,) for binding in reaching_bindings(name, module)]
    if not entries or any(entry[0] != "value" for entry in entries):
        return infer(name, module)
    kept = []
    for _, value, _, binding in entries:
        inferred = infer(value, module)
        applying = [constraint for guard, constraints in guards if constraint_applies(guard, binding, name)
                    for constraint in constraints]
        if all(satisfied(constraint, inferred, module) for constraint in applying):
            kept.append(inferred)
    return same_type(kept) if kept else RULED_OUT


def guards_of(name):
    """(guard node, [Constraint]) for each test that constrains the name where it is read, as get_constraints finds."""
    found = []
    collect_guards = True
    current = name
    while current is not None and not isinstance(current, FRAMES):
        parent = current.parent
        if isinstance(current, ast.GeneratorExp):
            collect_guards = False
        elif collect_guards and isinstance(current, ast.stmt):
            found += preceding_guards(current, name)
        if isinstance(parent, (ast.If, ast.IfExp)) and current is not parent.test:
            orelse = current in parent.orelse if isinstance(parent, ast.If) else current is parent.orelse
            add(found, parent, match(name, parent.test, orelse))
        elif isinstance(parent, ast.BoolOp):
            index = next(i for i, value in enumerate(parent.values) if value is current)
            add(found, parent, [constraint for value in parent.values[:index]
                                for constraint in match(name, value, isinstance(parent.op, ast.Or))])
        elif isinstance(parent, ast.comprehension) and any(test is current for test in parent.ifs):
            index = next(i for i, test in enumerate(parent.ifs) if test is current)
            add_tests(found, name, parent.ifs[:index])
        elif isinstance(parent, COMPREHENSIONS):
            generators = parent.generators
            if isinstance(current, ast.comprehension):
                generators = generators[:next(i for i, item in enumerate(generators) if item is current)]
            for generator in generators:
                add_tests(found, name, generator.ifs)
        current = parent
    return found


def add(found, guard, constraints):
    if constraints:
        found.append((guard, constraints))


def add_tests(found, name, tests):
    for test in tests:
        add(found, test, match(name, test))


def preceding_guards(statement, name):
    """The asserts before the statement in its block, and the ifs before it that no value can get past."""
    found = []
    for sibling in block_of(statement) or ():
        if sibling is statement:
            break
        if not isinstance(sibling, (ast.If, ast.Assert)) or name.id not in read_names(sibling.test):
            continue
        is_if = isinstance(sibling, ast.If)
        if not (is_if and lets_through(sibling.body, name)):
            add(found, sibling, match(name, sibling.test, is_if))
    return found


def read_names(test):
    return {node.id if isinstance(node, ast.Name) else node.attr
            for node in ast.walk(test) if isinstance(node, (ast.Name, ast.Attribute))}


def lets_through(body, name):
    """True if a value of the name from before the body can reach the code after it."""
    if isinstance(body[-1], EXITS):
        return False
    for statement in body:
        if isinstance(statement, ast.Assign):
            targets = statement.targets
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            targets = [statement.target]
        else:
            continue
        if any(isinstance(target, ast.Name) and target.id == name.id for target in targets):
            return False
    return True


def match(name, test, invert=False):
    """The constraints that a test puts on the name, as astroid's _match_constraint finds them."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return match(name, test.operand, not invert)
    if isinstance(test, ast.Name):
        return [Constraint("bool", invert, None)] if test.id == name.id else []
    if isinstance(test, ast.BoolOp):
        children = []
        for value in test.values:
            matched = match(name, value, invert)
            if not matched:
                return []
            children += matched
        return [Constraint("and" if isinstance(test.op, ast.And) else "or", invert, children)]
    if isinstance(test, ast.Call):
        return call_constraints(name, test, invert)
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        return compare_constraints(name, test, invert)
    return []


def call_constraints(name, call, invert):
    func = call.func
    if not isinstance(func, ast.Name) or call.keywords or not call.args or not same_name(call.args[0], name):
        return []
    if func.id == "isinstance" and len(call.args) == 2:
        return [Constraint("type", invert, call.args[1])]
    if func.id == "callable" and len(call.args) == 1:
        return [Constraint("callable", invert, None)]
    return []


def compare_constraints(name, compare, invert):
    left, op, right = compare.left, compare.ops[0], compare.comparators[0]
    found = []
    if isinstance(op, (ast.Is, ast.IsNot)) and same_name(left, name) and is_none(right):
        found.append(Constraint("none", invert if isinstance(op, ast.Is) else not invert, None))
    if isinstance(op, (ast.Eq, ast.NotEq)) and (same_name(left, name) or same_name(right, name)):
        operand = right if same_name(left, name) else left
        found.append(Constraint("equal", invert if isinstance(op, ast.Eq) else not invert, operand))
    return found


def same_name(node, name):
    return isinstance(node, ast.Name) and node.id == name.id


def is_none(node):
    return isinstance(node, ast.Constant) and node.value is None


def constraint_applies(guard, binding, name):
    """True if the guard's constraints apply to the value bound at `binding`, as astroid's constraint_applies decides.

    They don't apply to a value bound inside the guard, or bound after it where it can reach the read without
    passing the guard again.
    """
    if any(ancestor is guard for ancestor in ancestors(binding)):
        return False
    position = (binding.lineno, binding.col_offset)
    if position < (guard.end_lineno, guard.end_col_offset):
        return True
    return position > unconstrained_range_end(guard, name)


def unconstrained_range_end(guard, name):
    """The read itself, or the end of the outermost loop around the read that doesn't hold the guard."""
    end = None
    guard_ancestors = {id(node) for node in ancestors(guard)}
    for node in ancestors(name):
        if node is guard or id(node) in guard_ancestors:
            break
        if isinstance(node, LOOPS):
            end = node
    if end is None:
        return name.lineno, name.col_offset
    return end.end_lineno, end.end_col_offset


def satisfied(constraint, inferred, module):
    """False if the inferred value surely fails the constraint. An unknown value passes every constraint."""
    if inferred is None:
        return True
    kind, negate, operand = constraint
    if kind in ("and", "or"):
        results = [satisfied(child, inferred, module) for child in operand]
        return all(results) if (kind == "and") ^ negate else any(results)
    if kind == "none":
        return negate ^ (inferred.kind == "const" and inferred.value is None)
    outcome = test_outcome(kind, operand, inferred, module)
    return True if outcome is None else negate ^ outcome


def test_outcome(kind, operand, inferred, module):
    """Whether the value passes the test, or None if the file doesn't decide it."""
    if kind == "bool":
        return truth(inferred)
    if inferred.kind != "const":
        return None
    if kind == "callable":
        return False
    if kind == "type":
        classes = builtin_classes(operand, module)
        return isinstance(inferred.value, classes) if classes else None
    other = infer(operand, module)
    return inferred.value == other.value if other is not None and other.kind == "const" else None


def truth(inferred):
    if inferred.kind == "const":
        return bool(inferred.value)
    field = LITERAL_TRUTH.get(inferred.kind)
    if field and isinstance(inferred.value, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        return bool(getattr(inferred.value, field))
    return None


def builtin_classes(node, module):
    """The builtin types named by an isinstance class argument, or None if it names anything else."""
    names = node.elts if isinstance(node, ast.Tuple) else [node]
    classes = []
    for item in names:
        if not refers_to_builtin(item, module) or not isinstance(getattr(builtins, item.id), type):
            return None
        classes.append(getattr(builtins, item.id))
    return tuple(classes)
