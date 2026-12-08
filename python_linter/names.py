# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/utils.py. See NOTICE.

"""What a name refers to, judging only from this file, on top of the scopes model and astroid's lookup."""
import ast

from .astutils import BUILTIN_NAMES, COMPREHENSIONS, DEFINITIONS, FUNCTIONS, all_arguments
from .lookup import BUILTIN_BINDING, lookup
from .module import per_file, per_node

MAX_DEPTH = 8
# `os._exit` is `posix._exit` or `nt._exit` to astroid.
MODULE_ALIASES = {"os._exit": "posix._exit"}


def refers_to_builtin(name, module):
    """True if a Name is a builtin's name and no binding in the file reaches it, as astroid's lookup decides."""
    if not isinstance(name, ast.Name) or name.id not in BUILTIN_NAMES:
        return False
    return name.id not in _bound_names(module) or _lookup(name, module)[1] == [BUILTIN_BINDING]


def is_builtin_call(node, module, *names):
    """True if the node calls one of the named builtins."""
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id in names and refers_to_builtin(node.func, module))


def reaching_bindings(name, module):
    """The binding nodes that reach a Name where it is read, as astroid's lookup filters them.

    A builtin gives an empty list. See binding_node for the kinds of node.
    """
    scopes = module.scopes
    found = _lookup(name, module)[1]
    return [node for node in (binding_node(scopes, binding, name.id) for binding in found) if node is not None]


def scope_bindings(name, node, module):
    """Every binding node in the nearest scope that binds the name where `node` reads it, flow aside.

    Here and in local_bindings, a `del` statement doesn't bind the name.
    """
    scopes = module.scopes
    for scope in visible_scopes(scopes, node):
        found = scopes.locals(scope).get(name)
        if found:
            return _assigning_nodes(scopes, found, name)
    return []


@per_node
def local_bindings(scope, module):
    """{name: [binding nodes]} for the names a scope binds directly, in astroid's order."""
    scopes = module.scopes
    found = {}
    for name, nodes in scopes.locals(scope).items():
        converted = _assigning_nodes(scopes, nodes, name)
        if converted:
            found[name] = converted
    return found


def binding_scope(name, module):
    """The scope whose binding of the name a read of it sees, or None, and whether that scope is an outer one."""
    scopes = module.scopes
    nested = False
    for scope in visible_scopes(scopes, name):
        if scopes.locals(scope).get(name.id):
            return scope, nested
        nested = True
    return None, nested


def visible_scopes(scopes, node):
    """The scopes a read at the node looks in, innermost first. Class scopes around the first are skipped."""
    scope = scopes.scope(node)
    innermost = True
    while scope is not None:
        if innermost or not isinstance(scope, ast.ClassDef):
            yield scope
        innermost = False
        parent = scopes.parent(scope)
        scope = scopes.scope(parent) if parent is not None else None


def single_binding(name, node, module, last_definition_wins=False):
    """The only binding node of the name where `node` reads it, or None.

    With last_definition_wins=True, several bindings that are all definitions give the last one.
    """
    found = scope_bindings(name, node, module)
    if len(found) == 1 or (last_definition_wins and found and all(isinstance(item, DEFINITIONS) for item in found)):
        return found[-1]
    return None


def name_values(name, module):
    """The values a Name read can hold: assigned expressions, or the defining class, function or import statement.

    Returns None if a binding that reaches the read isn't a plain assignment. Astroid takes `*args` as a tuple and
    `**kwargs` as a dict. Other parameters can hold anything.
    """
    scopes = module.scopes
    scope, found = _lookup(name, module)
    if not found or found[0] is BUILTIN_BINDING or isinstance(scope, COMPREHENSIONS):
        return None
    values = []
    for binding in _binding_nodes(scopes, found, name.id):
        if isinstance(binding, ast.arg):
            return _parameter_values(binding)
        value = _binding_value(binding)
        if value is None:
            return None
        values.append(value)
    return values


def resolve(expr, module):
    """Follow names to their definition or assigned value.

    Gives a def, class or value node, an ast.arg for a parameter, or None if the name has no single binding.
    A binding counts as a "value" for `name = value` (the node is the value), a "definition" for a def or class,
    an "arg" for a parameter and "other" for any other binding.
    """
    for _ in range(MAX_DEPTH):
        if not isinstance(expr, ast.Name):
            return expr
        found = _reaching_entry(expr, module)
        if found is None:
            return None
        kind, expr = found
        if kind == "arg":
            return expr
    return None


def _reaching_entry(name, module):
    found = reaching_bindings(name, module)
    entry = binding_entry(found[0]) if len(found) == 1 else None
    return entry[:2] if entry is not None and entry[0] != "other" else None


def binding_entry(node):
    """(kind, node, position) for a binding node, with the kinds described in resolve.

    For `name = value` the node is the value and the position is the end of the statement.
    """
    if isinstance(node, ast.alias):
        node = node.parent
    position = (node.lineno, node.col_offset)
    if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
        return "definition", node, position
    if isinstance(node, ast.arg):
        function = node.parent.parent
        named = node is not function.args.vararg and node is not function.args.kwarg
        return "arg" if named else "other", node, position
    if isinstance(node, ast.Name) and _plain_value(node) is not None:
        return "value", node.parent.value, (node.parent.end_lineno, node.parent.end_col_offset)
    return "other", node, position


def _plain_value(name):
    """The value of `name = value`, `name: kind = value` or `name := value`, or None."""
    parent = name.parent
    if isinstance(parent, ast.Assign) and any(target is name for target in parent.targets):
        return parent.value
    if isinstance(parent, (ast.AnnAssign, ast.NamedExpr)) and parent.target is name:
        return parent.value
    return None


def is_parameter(name, module):
    """True if the name is a parameter of the function or lambda that binds it."""
    scope, _ = binding_scope(name, module)
    return isinstance(scope, (*FUNCTIONS, ast.Lambda)) and any(
        argument.arg == name.id for argument in all_arguments(scope))


def assigned_value(binding):
    """The value given to a name by a plain `name = value` assignment, or None."""
    if isinstance(binding, ast.Name):
        statement = binding.parent
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and statement.targets[0] is binding:
            return statement.value
    return None


def last_assigned_value(name, module):
    """The value in the last `name = value` before a Name, if plain assignments are all that bind the name."""
    found = scope_bindings(name.id, name, module)
    if not found or any(assigned_value(binding) is None for binding in found):
        return None
    position = (name.lineno, name.col_offset)
    earlier = [binding for binding in found if (binding.lineno, binding.col_offset) < position]
    return earlier[-1].parent.value if earlier else None


def qualified_name(node, module):
    """'sys.exit' for `sys.exit` or an imported `exit`, 'builtins.len' for a builtin, or None."""
    found = meaning(node, module)
    return found if isinstance(found, str) else None


def meaning(node, module):
    """What a name or attribute refers to: a qualified name as in qualified_name, or a definition in the file.

    A name with several meanings gives None, unless they are all definitions, which gives the last one.
    """
    found = meanings(node, module)
    if len(found) == 1:
        return found[0]
    if found and all(isinstance(item, DEFINITIONS) for item in found):
        return found[-1]
    return None


def meanings(node, module):
    """Everything a name or attribute may refer to, as in meaning. Unknown meanings are left out."""
    if isinstance(node, ast.Name):
        if refers_to_builtin(node, module):
            return [f"builtins.{node.id}"]
        found = reaching_bindings(node, module)
        if not all(isinstance(binding, (*DEFINITIONS, ast.alias)) for binding in found):
            return []
        names = [item if isinstance(item, DEFINITIONS) else imported_name(item, node.id) for item in found]
        return [name for name in names if name is not None]
    if isinstance(node, ast.Attribute):
        names = []
        for base in meanings(node.value, module):
            if isinstance(base, str) and not base.startswith("builtins."):
                name = f"{base}.{node.attr}"
                names.append(MODULE_ALIASES.get(name, name))
        return names
    return []


def imported_name(alias, name):
    """The full dotted name that an import binds to `name`, such as 'sys.exit', or None for a relative import."""
    statement = alias.parent
    if isinstance(statement, ast.ImportFrom):
        if statement.level:
            return None
        full = f"{statement.module}.{name if alias.name == '*' else alias.name}"
        return MODULE_ALIASES.get(full, full)
    return alias.name if alias.asname else alias.name.split(".")[0]


def binding_node(scopes, node, name):
    """The node that binds the name, from one of the scopes model's bindings, or None for a builtin.

    That is a Name, an arg (also for `*args` and `**kwargs`), a definition, an import's alias, an except handler,
    a match pattern, a type parameter, or the None constant that astroid binds `__module__` and its kind to.
    """
    if node is BUILTIN_BINDING:
        return None
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return next((alias for alias in node.names if _alias_binds(alias, node, name)), None)
    if isinstance(node, ast.arguments):
        return next((special for special in (node.vararg, node.kwarg) if special is not None and special.arg == name),
                    None)
    if isinstance(node, ast.Name) and scopes.name_node(node.parent) is node:
        return node.parent
    return node


@per_node
def _lookup(name, module):
    return lookup(module.scopes, name, name.id)


@per_file
def _bound_names(module):
    """Every name bound anywhere in the file. A read of any other name finds no binding."""
    return {name for _, names in module.scopes.all_scopes() for name in names}


def _alias_binds(alias, statement, name):
    if alias.name == "*":
        return True
    if isinstance(statement, ast.Import) and not alias.asname:
        return alias.name.split(".")[0] == name
    return (alias.asname or alias.name) == name


def _binding_nodes(scopes, nodes, name):
    found = (binding_node(scopes, node, name) for node in nodes if not isinstance(node, ast.Constant))
    return [node for node in found if node is not None]


def _assigning_nodes(scopes, nodes, name):
    return [node for node in _binding_nodes(scopes, nodes, name)
            if not (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Del))]


def _binding_value(binding):
    """The assigned value, the For node of a loop variable, a definition, or an import statement. Else None."""
    if isinstance(binding, ast.alias):
        return binding.parent
    if isinstance(binding, DEFINITIONS):
        return binding
    if not isinstance(binding, ast.Name):
        return None
    parent = binding.parent
    if isinstance(parent, ast.For) and parent.target is binding:
        return parent
    if isinstance(parent, ast.Assign) and any(target is binding for target in parent.targets):
        return parent.value
    if isinstance(parent, ast.AnnAssign) and parent.value is not None:
        return parent.value
    return None


def _parameter_values(argument):
    function = argument.parent.parent
    if argument is function.args.vararg:
        return [ast.Tuple(elts=[])]
    if argument is function.args.kwarg:
        return [ast.Dict(keys=[], values=[])]
    return None
