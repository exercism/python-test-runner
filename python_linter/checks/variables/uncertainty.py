# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py. See NOTICE.

"""Pylint's filters for definitions that may not have run, such as those under an `if` or in a `try`."""
import ast

from ...astutils import FUNCTIONS, holds
from ...module import per_node
from .inference import UNKNOWN, infer_constants, is_terminating_call

LOOPS = (ast.For, ast.AsyncFor, ast.While)
WITHS = (ast.With, ast.AsyncWith)
BRANCHING = (ast.If, ast.Try, *WITHS, *LOOPS, ast.Match)


def uncertain_nodes_if_tests(consumer, found_nodes, node):
    """Definitions under an `if` with no path through it that defines the name, raises or returns."""
    scopes = consumer.scopes
    if not scopes.contains(ast.If):
        return []
    uncertain = []
    for other in found_nodes:
        if isinstance(other, ast.arg):
            name = other.arg
        elif isinstance(other, ast.Name):
            if type(other.ctx) is not ast.Store:
                continue
            name = other.id
        elif isinstance(other, (ast.Import, ast.ImportFrom)):
            name = node.id
        elif isinstance(other, (*FUNCTIONS, ast.ClassDef)):
            name = other.name
        else:
            continue
        all_if = [n for n in scopes.if_ancestors(other) if not scopes.parent_of(n, node)]
        if not all_if:
            continue
        closest_if = all_if[0]
        if is_assign_name(node) and scopes.frame(node) is not scopes.frame(closest_if):
            continue
        outer_if = all_if[-1]
        if node_guarded_by_same_test(scopes, node, outer_if):
            continue
        if _cached_if_defines(consumer, name, outer_if):
            continue
        uncertain.append(other)
    return uncertain


def _cached_if_defines(consumer, name, outer_if):
    """inferred_to_define_name_raise_or_return, worked out once per name and `if`.

    A repeat replays the changes the first call made to the consumer's sets of names.
    """
    key = (name, outer_if)
    cached = consumer.if_results.get(key)
    if cached is None:
        consumer.changes = []
        result = inferred_to_define_name_raise_or_return(consumer, name, outer_if)
        cached = consumer.if_results[key] = (result, consumer.changes)
    else:
        for change, argument in cached[1]:
            change(argument)
    return cached[0]


def _record(consumer, change, name):
    change(name)
    consumer.changes.append((change, name))


def is_assign_name(node):
    return isinstance(node, ast.Name) and type(node.ctx) is ast.Store


def node_guarded_by_same_test(scopes, node, other_if):
    """True if an `if` around the node has the same test as `other_if`, as text or as constant values."""
    other_test = other_if.test.target if isinstance(other_if.test, ast.NamedExpr) else other_if.test
    other_text = _source(other_test, scopes.module)
    other_values = None
    for ancestor in scopes.ancestors(node):
        if not isinstance(ancestor, (ast.If, ast.IfExp)):
            continue
        if _source(ancestor.test, scopes.module) == other_text:
            return True
        if isinstance(ancestor.test, ast.Name):
            continue
        values = infer_constants(scopes, ancestor.test)
        if other_values is None:
            other_values = infer_constants(scopes, other_test)
        if len(values) != len(other_values) or UNKNOWN in values or UNKNOWN in other_values:
            continue
        if set(values) == set(other_values):
            return True
    return False


@per_node
def _source(node, module):
    return ast.unparse(node)


def inferred_to_define_name_raise_or_return(consumer, name, node):
    """True if some path through the node defines the name, raises or returns."""
    if isinstance(node, ast.Try):
        handlers = node.handlers
        return defines_name_raises_or_returns_recursive(consumer.scopes, name, node) or all(
            defines_name_raises_or_returns_recursive(consumer.scopes, name, handler) for handler in handlers)
    if isinstance(node, (*WITHS, *LOOPS)):
        return defines_name_raises_or_returns_recursive(consumer.scopes, name, node)
    if isinstance(node, ast.Match):
        return all(defines_name_raises_or_returns_recursive(consumer.scopes, name, case) for case in node.cases)
    return _if_node_defines(consumer, name, node)


def _if_node_defines(consumer, name, node):
    scopes = consumer.scopes
    if any(scopes.nodes_of_class(node, ast.Break, ast.Continue)):
        return True
    if defines_name_raises_or_returns(scopes, name, node):
        return True
    test = node.test.value if isinstance(node.test, ast.NamedExpr) else node.test
    values = infer_constants(scopes, test)
    only_search_else = True
    for value in values:
        if value is UNKNOWN or value is NotImplemented:
            only_search_else = False
            continue
        only_search_else = only_search_else and not value
    if values and only_search_else:
        _record(consumer, consumer.names_under_always_false_test.add, name)
        return _branch_handles_name(consumer, name, node.orelse)
    if_handles = _branch_handles_name(consumer, name, node.body)
    else_handles = _branch_handles_name(consumer, name, node.orelse)
    if if_handles and else_handles:
        _record(consumer, consumer.names_defined_under_one_branch_only.discard, name)
    elif if_handles != else_handles:
        _record(consumer, consumer.names_defined_under_one_branch_only.add, name)
    return if_handles and else_handles


def _branch_handles_name(consumer, name, statements):
    return any(
        defines_name_raises_or_returns(consumer.scopes, name, statement)
        or (isinstance(statement, BRANCHING) and inferred_to_define_name_raise_or_return(consumer, name, statement))
        for statement in statements)


def defines_name_raises_or_returns(scopes, name, node):
    if isinstance(node, (ast.Raise, ast.Assert, ast.Return, ast.Continue)):
        return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
        call = node.value
        if is_terminating_call(scopes, call) or (isinstance(call.func, ast.Name) and call.func.id == "assert_never"):
            return True
    if isinstance(node, ast.AnnAssign) and node.value and isinstance(node.target, ast.Name):
        return node.target.id == name
    if isinstance(node, ast.Assign):
        return any(isinstance(element, ast.Name) and element.id == name
                   for target in node.targets for element in all_elements(target))
    if isinstance(node, ast.If):
        return any(walrus.target.id == name for walrus in scopes.nodes_of_class(node, ast.NamedExpr))
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return any(alias.asname == name or alias.name == name or alias.name.startswith(name + ".")
                   for alias in node.names)
    if isinstance(node, WITHS):
        return any(isinstance(item.optional_vars, ast.Name) and item.optional_vars.id == name for item in node.items)
    if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
        return node.name == name
    if isinstance(node, ast.ExceptHandler):
        return node.name == name
    return False


def all_elements(node):
    """Every element of nested tuples and lists, with a starred element's value in its place."""
    if isinstance(node, (ast.Tuple, ast.List)):
        for child in node.elts:
            yield from all_elements(child)
    elif isinstance(node, ast.Starred):
        yield node.value
    else:
        yield node


def defines_name_raises_or_returns_recursive(scopes, name, node):
    for statement in scopes.children(node):
        if defines_name_raises_or_returns(scopes, name, statement):
            return True
        if isinstance(statement, (ast.If, *WITHS)):
            if any(defines_name_raises_or_returns(scopes, name, nested) for nested in scopes.children(statement)):
                return True
        elif isinstance(statement, ast.Try):
            if not statement.finalbody and defines_name_raises_or_returns_recursive(scopes, name, statement):
                return True
        elif isinstance(statement, ast.Match):
            return all(defines_name_raises_or_returns_recursive(scopes, name, case) for case in statement.cases)
    return False


def uncertain_nodes_in_except_blocks(scopes, found_nodes, node, node_statement):
    """Definitions in an except block that `node` is outside of."""
    if not scopes.contains(ast.ExceptHandler):
        return []
    uncertain = []
    for other in found_nodes:
        handler = scopes.first_ancestor(scopes.statement(other), ast.ExceptHandler)
        if handler is None or scopes.parent_of(handler, node):
            continue
        try_node = scopes.parent(handler)
        try_returns = any(isinstance(statement, ast.Return) for statement in try_node.body)
        else_returns = any(isinstance(statement, ast.Return) for statement in try_node.orelse)
        else_exits = any(isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)
                         and is_terminating_call(scopes, statement.value) for statement in try_node.orelse)
        else_continues = any(isinstance(statement, ast.Continue) for statement in try_node.orelse)
        statement_parent = scopes.parent(node_statement)
        if (else_continues and isinstance(statement_parent, LOOPS)
                and scopes.parent_of(scopes.parent(try_node), node_statement)):
            continue
        if try_returns or else_returns or else_exits:
            around = isinstance(statement_parent, ast.Try) and scopes.parent_of(scopes.parent(try_node), node_statement)
            if around and holds(statement_parent.finalbody, node_statement):
                uncertain.append(other)
            elif around and holds(statement_parent.orelse, node_statement):
                uncertain.append(other)
            elif all(defines_name_raises_or_returns_recursive(scopes, node.id, h) for h in try_node.handlers):
                continue
        if _loop_finishes_via_except(scopes, node, try_node):
            continue
        uncertain.append(other)
    return uncertain


def _loop_finishes_via_except(scopes, node, try_node):
    """True if the only way out of the loop without `break` is through the except handler (pylint#5683)."""
    if not try_node.orelse:
        return False
    loop = scopes.first_ancestor(node, LOOPS)
    if loop is None:
        return False
    if not any(statement is node or scopes.parent_of(statement, node) for statement in loop.orelse):
        return False
    break_statement = next((statement for statement in try_node.orelse if isinstance(statement, ast.Break)), None)
    if break_statement is None:
        return False

    def try_in_loop_body(candidate):
        return any(statement is try_node or scopes.parent_of(statement, try_node) for statement in candidate.body)

    if not try_in_loop_body(loop):
        if not any(isinstance(ancestor, (ast.For, ast.While)) and try_in_loop_body(ancestor)
                   for ancestor in scopes.ancestors(loop)):
            return False
    return not any(_continue_before_break(scopes, statement, break_statement) for statement in loop.body)


def _continue_before_break(scopes, statement, break_statement):
    if statement is break_statement:
        return False
    if isinstance(statement, ast.Continue):
        return True
    if isinstance(statement, LOOPS):
        return False
    return any(_continue_before_break(scopes, child, break_statement) for child in scopes.children(statement))


def _first_try_and_child(scopes, node):
    child = node
    for ancestor in scopes.ancestors(node):
        if isinstance(ancestor, ast.Try):
            return ancestor, child
        child = ancestor
    return None, None


def uncertain_nodes_in_try_blocks_when_evaluating_except_blocks(scopes, found_nodes, node_statement):
    """Definitions in a try block, seen from one of its except handlers."""
    if not scopes.contains(ast.ExceptHandler):
        return []
    handler = scopes.first_ancestor(node_statement, ast.ExceptHandler)
    if handler is None:
        return []
    uncertain = []
    for other in found_nodes:
        other_statement = scopes.statement(other)
        if other_statement is handler:
            continue
        try_node, child = _first_try_and_child(scopes, other_statement)
        if try_node is None or not holds(try_node.body, child):
            continue
        if not any(holds(try_node.handlers, handler) or any(ancestor is other_handler
                                                              for ancestor in scopes.ancestors(handler))
                   for other_handler in try_node.handlers):
            continue
        uncertain.append(other)
    return uncertain


def uncertain_nodes_in_try_blocks_when_evaluating_finally_blocks(scopes, found_nodes, node_statement, name):
    """Definitions in a try block, seen from its finally block."""
    if not scopes.contains(ast.Try):
        return []
    closest_try, child = _first_try_and_child(scopes, node_statement)
    if closest_try is None or not holds(closest_try.finalbody, child):
        return []
    uncertain = []
    for other in found_nodes:
        other_try, other_child = _first_try_and_child(scopes, scopes.statement(other))
        if other_try is None or not holds(other_try.body, other_child):
            continue
        if other_try is not closest_try and not any(
                statement is closest_try or scopes.parent_of(statement, closest_try)
                for statement in other_try.finalbody):
            continue
        if other_try.handlers and all(defines_name_raises_or_returns_recursive(scopes, name, handler)
                                      for handler in other_try.handlers):
            continue
        uncertain.append(other)
    return uncertain
