# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py and pylint/checkers/utils.py. See NOTICE.

"""Undefined names and names used before assignment, found by consuming each scope's names in order."""
import ast

from ...astutils import BUILTIN_NAMES, FUNCTIONS
from ...lookup import are_exclusive, catches
from ...scopes import MODULE_SCOPE_ATTRS, TYPE_PARAMS
from .annotations import in_type_annotation_context
from .closures import check_late_binding_closure
from .consumer import is_nonlocal_name
from .defined_before import is_default_argument, is_defined_before
from .definitions import is_method
from .inference import in_type_checking_block, first_qualified_name, safe_constant
from .violation import (defined_in_function_definition, ignore_class_scope, is_ancestor_name, is_only_type_assignment,
                        is_variable_violation)

CONTINUE, RETURN = "continue", "return"
PYLINT_BUILTINS = BUILTIN_NAMES | {"__builtins__"}
NAME_ERROR = ("NameError",)


def check_name(checker, node, stmt):
    """Pylint's _undefined_and_used_before_checker: look for the name's definition from the inner scope out."""
    scopes = checker.scopes
    frame = scopes.scope(stmt)
    stack = checker.to_consume
    start = len(stack) - 1
    base_scope_type = stack[start].scope_type
    for index in range(start, -1, -1):
        consumer = stack[index]
        if should_node_be_skipped(checker, node, consumer, index == start):
            continue
        action, nodes_to_consume = check_consumer(checker, node, stmt, frame, consumer, base_scope_type)
        if nodes_to_consume:
            consumer.mark_as_consumed(node.id, nodes_to_consume + consumer.consumed_uncertain[node.id])
        if action == RETURN:
            return
    if not (node.id in MODULE_SCOPE_ATTRS or node.id in PYLINT_BUILTINS or (
            node.id == "__class__" and any(isinstance(a, FUNCTIONS) and is_method(scopes, a)
                                           for a in scopes.ancestors(node)))) and not ignores_name_error(checker, node):
        if not checker.has_wildcard_import:
            checker.add("undefined-variable", node, node.id)


def should_node_be_skipped(checker, node, consumer, is_start_index):
    scopes = checker.scopes
    scope = consumer.node
    if consumer.scope_type == "class":
        if is_ancestor_name(scopes, scope, node) or (not is_start_index and ignore_class_scope(checker, node)):
            return not any(node.id == param.name for param in scope.type_params)
        parent = scopes.parent(node)
        return isinstance(parent, ast.keyword) and isinstance(scopes.parent(parent), ast.ClassDef)
    if consumer.scope_type == "function" and defined_in_function_definition(scopes, node, scope):
        return not any(node.id == param.name for param in scope.type_params)
    return consumer.scope_type == "lambda" and is_default_argument(scopes, node, scope)


def check_consumer(checker, node, stmt, frame, consumer, base_scope_type):
    """Pylint's _check_consumer: report what this scope says about the name, and what to mark as used."""
    scopes = checker.scopes
    if node.id in consumer.consumed:
        check_late_binding_closure(checker, node)
        return RETURN, None
    found = consumer.get_next_to_consume(node)
    if found is None:
        return CONTINUE, None
    if not found:
        reported = report_unfound_name_definition(checker, node, consumer)
        uncertain = consumer.consumed_uncertain[node.id]
        return RETURN, filter_type_checking_definitions(checker, node, uncertain, reported)
    check_late_binding_closure(checker, node)
    defnode = assign_parent(scopes, found[0])
    defstmt = scopes.statement(defnode)
    defframe = scopes.frame(defstmt)
    is_recursive_klass = (frame is defframe and scopes.parent_of(defframe, node)
                          and isinstance(defframe, ast.ClassDef) and node.id == defframe.name)
    if is_recursive_klass and scopes.first_ancestor(node, ast.Lambda) and not (
            is_default_argument(scopes, node) and scopes.scope(scopes.parent(scopes.scope(node))) is defframe):
        return RETURN, None
    maybe_before_assign, annotation_return, use_outer_definition = is_variable_violation(
        checker, node, defnode, stmt, defstmt, frame, defframe, base_scope_type, is_recursive_klass)
    if use_outer_definition:
        return CONTINUE, None
    if (maybe_before_assign and not is_defined_before(scopes, node)
            and not are_exclusive(stmt, defstmt, NAME_ERROR)):
        defined_by_stmt = defstmt is stmt and type(node.ctx) is not ast.Load
        if is_recursive_klass or defined_by_stmt or annotation_return or isinstance(defstmt, ast.Delete):
            if not ignores_name_error(checker, node) and not (
                    checker.postponed and isinstance(stmt, (ast.AnnAssign, *FUNCTIONS, ast.arguments))
                    and node.id in scopes.locals(scopes.root)):
                return CONTINUE, [node] if defined_by_stmt else None
        elif base_scope_type != "lambda":
            if not _annotation_not_evaluated(checker, node, stmt):
                checker.add("used-before-assignment", node, node.id)
                return RETURN, found
        elif (isinstance(frame, ast.ClassDef) and node.id in scopes.locals(frame)
              and scopes.fromlineno(stmt) <= scopes.fromlineno(defstmt)):
            checker.add("used-before-assignment", node, node.id)
    elif node.id not in PYLINT_BUILTINS and is_only_type_assignment(scopes, node, defstmt):
        if scopes.locals(scopes.scope(node)).get(node.id):
            checker.add("used-before-assignment", node, node.id)
        else:
            checker.add("undefined-variable", node, node.id)
        return RETURN, found
    elif isinstance(defstmt, ast.ClassDef) and not any(defnode is param for param in defframe.type_params):
        return first_level_self_reference(checker, node, defstmt, found)
    elif isinstance(defnode, ast.NamedExpr):
        parent = scopes.parent(defnode)
        if isinstance(parent, ast.IfExp) and is_never_evaluated(scopes, defnode, parent):
            checker.add("undefined-variable", node, node.id)
            return RETURN, found
    return RETURN, found


def _annotation_not_evaluated(checker, node, stmt):
    scopes = checker.scopes
    if isinstance(stmt, ast.AnnAssign) and (checker.postponed or scopes.first_ancestor(stmt, FUNCTIONS)):
        return True
    if checker.postponed and isinstance(stmt, FUNCTIONS):
        defaults = [*stmt.args.defaults, *(d for d in stmt.args.kw_defaults if d is not None)]
        return not any(node is default for default in defaults)
    return isinstance(stmt, ast.TypeAlias)


def assign_parent(scopes, node):
    """The first parent that isn't a name, tuple or list being assigned to."""
    while (isinstance(node, (ast.arg, ast.Tuple, ast.List))
           or (isinstance(node, ast.Name) and type(node.ctx) is ast.Store)):
        node = scopes.parent(node)
    return node


def first_level_self_reference(checker, node, defstmt, found):
    """A method's annotation or default value that names its own class."""
    scopes = checker.scopes
    frame = scopes.frame(node)
    if scopes.parent(frame) is defstmt and scopes.statement(node) is frame:
        if in_type_annotation_context(scopes, node):
            return (RETURN, None) if checker.postponed else (CONTINUE, None)
        parent = scopes.parent(node)
        if isinstance(parent, ast.Call) and isinstance(scopes.parent(parent), ast.arguments):
            return CONTINUE, None
    return RETURN, found


def is_never_evaluated(scopes, defnode, ifexp):
    known, value = safe_constant(scopes, ifexp.test)
    if not known:
        return False
    return (value == True and defnode is ifexp.orelse) or (value == False and defnode is ifexp.body)  # noqa: E712


def report_unfound_name_definition(checker, node, consumer):
    """Report a name with every definition filtered out as possibly not run. Return True if reported."""
    scopes = checker.scopes
    if (checker.postponed and in_type_annotation_context(scopes, node)) or scopes.first_ancestor(
            node, (ast.TypeAlias, *TYPE_PARAMS)):
        return False
    if node.id in PYLINT_BUILTINS or _is_variable_annotation_in_function(scopes, node):
        return False
    if _has_nonlocal_in_enclosing_frame(scopes, node, consumer.consumed_uncertain.get(node.id, [])):
        return False
    if any(scope is scopes.scope(node) for scope in checker.reported_type_checking_scopes.get(node.id, ())):
        return False
    if node.id in consumer.names_defined_under_one_branch_only:
        checker.add("possibly-used-before-assignment", node, node.id)
    else:
        checker.add("used-before-assignment", node, node.id)
    return True


def _is_variable_annotation_in_function(scopes, node):
    annotated = scopes.first_ancestor(node, ast.AnnAssign)
    return bool(annotated and (node is annotated.annotation or scopes.parent_of(annotated.annotation, node))
                and scopes.first_ancestor(annotated, FUNCTIONS))


def _has_nonlocal_in_enclosing_frame(scopes, node, uncertain_definitions):
    defining_frames = {scopes.frame(definition) for definition in uncertain_definitions}
    frame = scopes.frame(node)
    enclosing = False
    while frame is not None and not enclosing:
        enclosing = all(frame is defining or scopes.parent_of(frame, defining) for defining in defining_frames)
        if enclosing and is_nonlocal_name(scopes, node, frame):
            return True
        parent = scopes.parent(frame)
        frame = scopes.frame(parent) if parent is not None else None
    return False


def filter_type_checking_definitions(checker, node, nodes_to_consume, reported):
    """Leave out imports and classes under `if TYPE_CHECKING:`, and remember the scope if this use was reported."""
    scopes = checker.scopes
    guarded = [n for n in nodes_to_consume if isinstance(n, (ast.Import, ast.ImportFrom, ast.ClassDef))
               and in_type_checking_block(scopes, n)]
    if guarded and reported:
        checker.reported_type_checking_scopes.setdefault(node.id, []).append(scopes.scope(node))
    return [n for n in nodes_to_consume if not any(n is g for g in guarded)]


def ignores_name_error(checker, node):
    """True if the node is in a `try` that catches NameError, or in `with suppress(NameError)`."""
    scopes = checker.scopes
    current = node
    while current is not None and not isinstance(scopes.parent(current), (ast.ExceptHandler, ast.Try)):
        current = scopes.parent(current)
    context = scopes.parent(current) if current is not None else None
    if isinstance(context, ast.Try) and any(handler.type and catches(handler, NAME_ERROR)
                                            for handler in context.handlers):
        return True
    for ancestor in scopes.ancestors(node):
        if isinstance(ancestor, (ast.With, ast.AsyncWith)) and any(
                _suppresses_name_error(checker, item.context_expr) for item in ancestor.items):
            return True
    return False


def _suppresses_name_error(checker, call):
    if not isinstance(call, ast.Call) or first_qualified_name(checker.scopes, call.func) != "contextlib.suppress":
        return False
    for argument in call.args:
        elements = argument.elts if isinstance(argument, ast.Tuple) else [argument]
        if any(isinstance(element, ast.Name) and element.id == "NameError" for element in elements):
            return True
    return False
