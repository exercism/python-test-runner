# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py. See NOTICE.

"""Pylint's _is_variable_violation: whether a name may be used before the definition that was found."""
import ast

from ...astutils import BUILTIN_NAMES, COMPREHENSIONS, FUNCTIONS, all_arguments, holds
from ...lookup import lookup
from ...module import per_node
from ...scopes import MODULE_SCOPE_ATTRS
from .consumer import is_before, is_nonlocal_name

NODES_WITH_VALUE = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return, ast.Match, ast.TypeAlias)


def is_variable_violation(checker, node, defnode, stmt, defstmt, frame, defframe, base_scope_type,
                          is_recursive_klass):
    """Return (maybe_before_assign, annotation_return, use_outer_definition)."""
    scopes = checker.scopes
    maybe_before_assign = True
    annotation_return = False
    use_outer_definition = False
    def_in_class_body = is_def_in_class_body(scopes, defstmt, frame)
    if def_in_class_body:
        defframe = frame
    if frame is not defframe:
        maybe_before_assign = detect_global_scope(scopes, node, frame, defframe)
    elif scopes.parent(defframe) is None:
        if node.id in MODULE_SCOPE_ATTRS or node.id in BUILTIN_NAMES:
            maybe_before_assign = False
    else:
        forbid_lookup = ((isinstance(frame, FUNCTIONS) or isinstance(scopes.frame(node), ast.Lambda))
                         and assigned_locally(scopes, node))
        if not forbid_lookup and has_outer_binding(scopes, node.id, defframe, frame if def_in_class_body else None):
            maybe_before_assign = False
            use_outer_definition = stmt is defstmt and not isinstance(defnode, ast.comprehension)
        elif node.id in scopes.locals(defframe):
            maybe_before_assign = not is_nonlocal_name(scopes, node, defframe)

    fromlineno = scopes.fromlineno
    if base_scope_type == "lambda" and isinstance(frame, ast.ClassDef) and node.id in scopes.locals(frame):
        maybe_before_assign = not (
            isinstance(defnode, ast.arguments) and any(node is default for default in defnode.defaults)
            and fromlineno(scopes.locals(frame)[node.id][0]) < fromlineno(defstmt))
    elif isinstance(defframe, ast.ClassDef) and isinstance(frame, FUNCTIONS):
        if node is frame.returns:
            if scopes.parent_of(defframe, frame.returns):
                annotation_return = True
                definitions = scopes.locals(defframe).get(node.id)
                if definitions:
                    line = scopes.lineno(definitions[0])
                    maybe_before_assign = line is not None and line >= scopes.lineno(frame)
                else:
                    maybe_before_assign = True
            elif _nested_function_in_module_class(scopes, frame, defframe):
                annotation_return = True
                maybe_before_assign = False
        if isinstance(scopes.parent(node), ast.arguments):
            maybe_before_assign = fromlineno(stmt) <= fromlineno(defstmt)
    elif is_recursive_klass:
        maybe_before_assign = True
    else:
        maybe_before_assign = maybe_before_assign and fromlineno(stmt) <= fromlineno(defstmt)
        if maybe_before_assign and fromlineno(stmt) == fromlineno(defstmt):
            maybe_before_assign = _same_line_violation(scopes, node, defnode, stmt, defstmt, frame, defframe)
    return maybe_before_assign, annotation_return, use_outer_definition


def _nested_function_in_module_class(scopes, frame, defframe):
    defframe_parent = scopes.parent(defframe)
    frame_ancestors = list(scopes.ancestors(frame))
    return (isinstance(defframe_parent, ast.Module) and any(isinstance(a, FUNCTIONS) for a in frame_ancestors)
            and frame_ancestors[-1] is defframe_parent)


def _same_line_violation(scopes, node, defnode, stmt, defstmt, frame, defframe):
    in_frame = frame is defframe and scopes.parent_of(defframe, node)
    if isinstance(defframe, FUNCTIONS) and in_frame and (holds(defframe.type_params, defnode) or stmt is not defstmt):
        return False
    if (isinstance(defstmt, NODES_WITH_VALUE) and maybe_used_and_assigned_at_once(defstmt) and in_frame
            and stmt is defstmt):
        return False
    walrus_here = (isinstance(defnode, ast.NamedExpr) and frame is defframe and scopes.parent_of(defframe, stmt)
                   and stmt is defstmt)
    if walrus_here and is_before(defnode, node):
        return defnode.value is node or any(a is defnode.value for a in scopes.ancestors(node))
    if walrus_here and is_assigned_in_comprehension_condition(scopes, node, defnode):
        return False
    if isinstance(defframe, ast.ClassDef) and holds(defframe.type_params, defnode):
        return False
    return True


def maybe_used_and_assigned_at_once(defstmt):
    """True if the statement can use and assign a name at once, as in `x = b if (b := True) else False`."""
    if isinstance(defstmt, ast.Match):
        return any(case.guard for case in defstmt.cases)
    if isinstance(defstmt, (ast.IfExp, ast.TypeAlias)):
        return True
    value = defstmt.value
    if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
        return any(isinstance(element, ast.IfExp) for element in value.elts)
    if isinstance(value, ast.IfExp) or (isinstance(value, ast.Lambda) and isinstance(value.body, ast.IfExp)):
        return True
    if isinstance(value, ast.Dict):
        return any(isinstance(item, ast.IfExp) for item in (*value.keys, *value.values))
    if not isinstance(value, ast.Call):
        return False
    return any(
        any(isinstance(keyword.value, ast.IfExp) for keyword in call.keywords)
        or any(isinstance(argument, ast.IfExp) for argument in call.args)
        or (isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.IfExp))
        for call in ast.walk(value) if isinstance(call, ast.Call))


def is_def_in_class_body(scopes, defstmt, frame):
    """True for a def or class statement directly in the class body being looked at."""
    return (isinstance(defstmt, (*FUNCTIONS, ast.ClassDef)) and isinstance(frame, ast.ClassDef)
            and scopes.frame(scopes.parent(defstmt)) is frame)


def has_outer_binding(scopes, name, defframe, class_node):
    """True if the name has a module-level or builtin binding, existing when class_node's body runs if given."""
    root = scopes.root
    lookup_scope, bindings = lookup(scopes, root, name)
    if class_node is None:
        return bool(bindings)
    if not bindings:
        return False
    if lookup_scope is not root or any(isinstance(a, (*FUNCTIONS, ast.Lambda)) for a in scopes.ancestors(class_node)):
        return True
    return any((line := scopes.lineno(binding)) is not None and line < class_node.lineno for binding in bindings)


def detect_global_scope(scopes, node, frame, defframe):
    """True if the two frames share a global scope, so that a definition later in the file fails."""
    if scopes.lineno(defframe) is None:
        return False
    scope = scopes.scope(scopes.parent(frame)) if scopes.parent(frame) is not None else None
    def_scope = scopes.scope(scopes.parent(defframe)) if scopes.parent(defframe) is not None else None
    if (isinstance(frame, ast.ClassDef) and scope is not def_scope
            and scope is scopes.first_ancestor(node, FUNCTIONS)):
        return False
    if isinstance(frame, FUNCTIONS):
        if scopes.parent_of(frame, defframe):
            return node.lineno < scopes.lineno(defframe)
        if not isinstance(scopes.parent(node), (*FUNCTIONS, ast.arguments)):
            return False
    break_scopes = []
    for current in (scope or frame, def_scope):
        while current is not None:
            if not isinstance(current, (ast.ClassDef, ast.Module)):
                break_scopes.append(current)
                break
            parent = scopes.parent(current)
            current = scopes.scope(parent) if parent is not None else None
    if len(set(break_scopes)) > 1:
        return False
    return scopes.lineno(frame) < scopes.lineno(defframe)


def is_evaluated_when_true(scopes, node, condition):
    """True if `node` always runs when `condition` is true: `a or (y := b)` skips it, `a and (y := b)` doesn't."""
    may_be_skipped = False
    while node is not condition:
        parent = scopes.parent(node)
        if isinstance(parent, ast.BoolOp) and node is not parent.values[0]:
            if isinstance(parent.op, ast.Or):
                return False
            may_be_skipped = True
        elif isinstance(parent, ast.IfExp) and node is not parent.test:
            return False
        elif may_be_skipped and not (isinstance(parent, ast.BoolOp) and isinstance(parent.op, ast.And)):
            return False
        node = parent
    return True


def is_assigned_in_comprehension_condition(scopes, node, defnode):
    """True for a name used in a comprehension's element and assigned in its condition: `[y for x in d if (y := x)]`."""
    comprehension = scopes.first_ancestor(defnode, ast.comprehension)
    if comprehension is None:
        return False
    condition = next((c for c in comprehension.ifs if c is defnode or scopes.parent_of(c, defnode)), None)
    if condition is None or not is_evaluated_when_true(scopes, defnode, condition):
        return False
    if any(name.id == node.id and not _shadowed_in_nested_scope(scopes, name, defnode)
           for name in scopes.nodes_of_class(defnode.value, ast.Name) if type(name.ctx) is ast.Load):
        return False
    owner = scopes.parent(comprehension)
    elements = (owner.key, owner.value) if isinstance(owner, ast.DictComp) else (owner.elt,)
    return any(element is node or scopes.parent_of(element, node) for element in elements)


def _shadowed_in_nested_scope(scopes, name, defnode):
    defscope = scopes.scope(defnode)
    scope = scopes.scope(name)
    while scope is not defscope:
        if name.id in scopes.locals(scope):
            return True
        scope = scopes.scope(scopes.parent(scope))
    return False


def is_only_type_assignment(scopes, node, defstmt):
    """True if the variable only gets an annotation and never a value."""
    if not (isinstance(defstmt, ast.AnnAssign) and defstmt.value is None):
        return False
    defstmt_frame = scopes.frame(defstmt)
    node_frame = scopes.frame(node)
    stop = scopes.parent(defstmt_frame)
    parent = node
    while parent is not None and parent is not stop:
        parent_scope = scopes.scope(parent)
        for inner in scopes.nodes_of_class(parent_scope, FUNCTIONS):
            if inner is not parent_scope and _assigns_nonlocal(scopes, inner, node.id):
                return False
        for ref in scopes.locals(parent_scope).get(node.id, []):
            ref_parent = scopes.parent(ref)
            if (defstmt_frame is node_frame and (scopes.lineno(ref) or 0) > node.lineno
                    and not (isinstance(ref_parent, ast.NamedExpr)
                             and is_assigned_in_comprehension_condition(scopes, node, ref_parent))):
                break
            if (not isinstance(ref_parent, ast.AnnAssign) or ref_parent.value) and not (
                    isinstance(ref_parent, ast.NamedExpr)
                    and any(a is ref_parent.value for a in scopes.ancestors(node))):
                return False
        parent = scopes.parent(parent_scope)
    return True


def _assigns_nonlocal(scopes, function, name):
    return (any(name in statement.names for statement in scopes.nodes_of_class(function, ast.Nonlocal))
            and any(isinstance(n, ast.arg) and n.arg == name or isinstance(n, ast.Name) and n.id == name
                    and type(n.ctx) is ast.Store for n in scopes.nodes_of_class(function, (ast.Name, ast.arg))))


def is_ancestor_name(scopes, frame, node):
    """True if the node is in the bases of the class `frame`."""
    return isinstance(frame, ast.ClassDef) and type(node.ctx) is ast.Load and any(
        base is node or scopes.parent_of(base, node) for base in frame.bases)


def defined_in_function_definition(scopes, node, frame):
    """True if the node is in a function's annotations, defaults, decorators or return annotation."""
    if not isinstance(frame, FUNCTIONS) or scopes.statement(node) is not frame:
        return False
    returns = frame.returns
    return (scopes.parent_of(frame.args, node)
            or any(decorator is node or scopes.parent_of(decorator, node) for decorator in frame.decorator_list)
            or (returns is not None and (node is returns or scopes.parent_of(returns, node))))


def in_lambda_or_comprehension_body(scopes, node, frame):
    """True if the node is in a lambda's or comprehension's body, which can't see the class's attributes."""
    child = node
    parent = scopes.parent(node)
    while parent is not None:
        if parent is frame:
            return False
        if isinstance(parent, ast.Lambda) and child is not parent.args:
            return True
        if isinstance(parent, ast.comprehension) and child is not parent.iter:
            return True
        if isinstance(parent, COMPREHENSIONS) and not (parent.generators and child is parent.generators[0]):
            return True
        child = parent
        parent = scopes.parent(parent)
    return False


def ignore_class_scope(checker, node):
    """True unless the node is a class-level name, such as a default value, that may use the class's names."""
    scopes = checker.scopes
    frame = scopes.scope(scopes.statement(node))
    in_definition = defined_in_function_definition(scopes, node, frame)
    if in_definition or is_ancestor_name(scopes, frame, node):
        frame_locals = scopes.locals(scopes.scope(scopes.parent(frame)))
    else:
        frame_locals = scopes.locals(frame)
    return not ((isinstance(frame, ast.ClassDef) or in_definition)
                and not in_lambda_or_comprehension_body(scopes, node, frame) and node.id in frame_locals)


def assigned_locally(scopes, node):
    """True if the name's scope assigns or imports it, or it is a parameter of an enclosing lambda."""
    scope = scopes.scope(node)
    if node.id in _assigned_names(scope, scopes.module) or _imported_in_frame(scopes, node.id, scope):
        return True
    while isinstance(scope, (ast.Lambda, *COMPREHENSIONS)):
        if isinstance(scope, ast.Lambda) and any(a.arg == node.id for a in all_arguments(scope)) and not (
                scopes.parent_of(scope.args, node)):
            return True
        scope = scopes.scope(scopes.parent(scope))
    return False


@per_node
def _assigned_names(scope, module):
    found = module.scopes.nodes_of_class(scope, (ast.Name, ast.arg))
    return {node.arg if isinstance(node, ast.arg) else node.id for node in found
            if isinstance(node, ast.arg) or type(node.ctx) is ast.Store}


def _imported_in_frame(scopes, name, frame):
    """Pylint's _find_frame_imports: an import of the name in the scope that isn't declared global."""
    if any(name in statement.names for statement in scopes.nodes_of_class(frame, ast.Global)):
        return False
    return any((alias.asname or alias.name) == name
               for statement in scopes.nodes_of_class(frame, (ast.Import, ast.ImportFrom)) for alias in statement.names)
