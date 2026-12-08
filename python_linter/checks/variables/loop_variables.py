# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py. See NOTICE.

"""undefined-loop-variable: a loop variable used after a loop that may not have run."""
import ast

from ...astutils import COMPREHENSIONS, FUNCTIONS
from ...lookup import BUILTIN_BINDING, lookup
from ...names import refers_to_builtin
from ...scopes import STATEMENTS
from .inference import MAX_DEPTH, NO_RETURN_QNAMES, called_function, first_qualified_name

LOOP_ASSIGNS = (ast.For, ast.AsyncFor, ast.comprehension, ast.GeneratorExp)
ELSE_EXITS = (ast.Return, ast.Raise, ast.Break, ast.Continue)
SEQUENCES = (ast.List, ast.Tuple, ast.Set, ast.Dict)


def check_loop_variable(checker, node):
    """Report a name whose only definition is a loop variable, used after a loop that might not have run."""
    if node.id not in checker.loop_target_names:
        return
    scopes = checker.scopes
    bindings = [b for b in checker.lookup(node)[1] if b is not BUILTIN_BINDING]
    scope = scopes.scope(node)
    if isinstance(scope, (ast.Lambda, *FUNCTIONS)) and any(scopes.parent_of(scopes.scope(b), scope) for b in bindings):
        return
    bindings = _visible_bindings(scopes, node, bindings)
    if len(bindings) != 1:
        return
    assign = scopes.assign_type(bindings[0])
    if not (isinstance(assign, LOOP_ASSIGNS) and scopes.statement(assign) is not scopes.statement(node)):
        return
    if not isinstance(assign, (ast.For, ast.AsyncFor)):
        checker.add("undefined-loop-variable", node, node.id)
        return
    for statement in assign.orelse:
        if isinstance(statement, ELSE_EXITS) or _calls_no_return(scopes, statement):
            return
    if _assigned_by_comprehension_walrus(scopes, node, scope):
        return
    if not iterates_at_least_once(scopes, assign.iter):
        checker.add("undefined-loop-variable", node, node.id)


def _visible_bindings(scopes, node, bindings):
    first = bindings[0] if bindings else None
    root = scopes.root
    if first is None or (scopes.parent(first) is root and scopes.parent_of(root, node)) or (
            isinstance(first, STATEMENTS)
            or (not isinstance(scopes.parent(first), ast.Module) and scopes.parent_of(scopes.statement(first), node))):
        kept = []
    else:
        kept = [first]
    for index, binding in enumerate(bindings[1:]):
        statement = scopes.statement(bindings[index])
        if scopes.parent_of(statement, binding) and not _in_for_else(scopes, statement, binding):
            continue
        kept.append(binding)
    return kept


def _in_for_else(scopes, parent, statement):
    return isinstance(parent, (ast.For, ast.AsyncFor)) and any(
        item is statement or scopes.parent_of(item, statement) for item in parent.orelse)


def _calls_no_return(scopes, statement):
    if not (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)):
        return False
    function = called_function(scopes, statement.value)
    return (function is not None and function.returns is not None
            and first_qualified_name(scopes, function.returns) in NO_RETURN_QNAMES)


def _assigned_by_comprehension_walrus(scopes, node, scope):
    walrus = scopes.first_ancestor(node, ast.NamedExpr)
    comprehension = walrus and scopes.first_ancestor(walrus, ast.comprehension)
    owner = comprehension and scopes.first_ancestor(comprehension, COMPREHENSIONS)
    return bool(owner and scopes.scope(scopes.parent(owner)) is scope and node.id in scopes.locals(owner))


def iterates_at_least_once(scopes, iterable, depth=0):
    """True if astroid's first guess for the iterable is a range() or a non-empty literal container."""
    if depth > MAX_DEPTH:
        return False
    func = getattr(iterable, "func", None)
    if isinstance(iterable, ast.Call) and isinstance(func, ast.Name) and refers_to_builtin(func, scopes.module):
        if iterable.func.id == "range":
            return True
        if iterable.func.id == "enumerate":
            return bool(iterable.args) and iterates_at_least_once(scopes, iterable.args[0], depth + 1)
        return False
    if isinstance(iterable, ast.IfExp):
        return iterates_at_least_once(scopes, iterable.body, depth + 1)
    if isinstance(iterable, SEQUENCES):
        return bool(iterable.keys if isinstance(iterable, ast.Dict) else iterable.elts)
    if isinstance(iterable, ast.Name):
        value = _first_value(scopes, _first_binding(scopes, iterable))
        return value is not None and iterates_at_least_once(scopes, value, depth + 1)
    if isinstance(iterable, ast.Call):
        function = called_function(scopes, iterable)
        returned = function and next((n.value for n in scopes.nodes_of_class(function, ast.Return, (*FUNCTIONS,
                                      ast.Lambda, ast.ClassDef)) if n.value is not None), None)
        return returned is not None and iterates_at_least_once(scopes, returned, depth + 1)
    return False


def _first_binding(scopes, name):
    bindings = lookup(scopes, name, name.id)[1]
    return bindings[0] if bindings else None


def _first_value(scopes, binding):
    """The value astroid infers first for a binding: an assigned value, or a parameter's default."""
    if binding is None:
        return None
    if isinstance(binding, ast.arg):
        arguments = scopes.parent(binding)
        positional = [*arguments.posonlyargs, *arguments.args]
        for index, argument in enumerate(positional):
            if argument is binding:
                offset = index - (len(positional) - len(arguments.defaults))
                return arguments.defaults[offset] if offset >= 0 else None
        for index, argument in enumerate(arguments.kwonlyargs):
            if argument is binding:
                return arguments.kw_defaults[index]
        return None
    parent = scopes.parent(binding) if isinstance(binding, ast.Name) else None
    if isinstance(parent, (ast.Assign, ast.AnnAssign)) and (isinstance(parent, ast.AnnAssign)
                                                            or len(parent.targets) == 1):
        return parent.value
    return None
