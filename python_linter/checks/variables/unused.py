# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py and pylint/checkers/utils.py. See NOTICE.

"""Unused variables, arguments and imports: the names a scope still has to consume when the walk leaves it."""
import ast
import re
from collections import defaultdict

from ...astutils import COMPREHENSIONS, FUNCTIONS, all_arguments
from ...classes.members import is_abstract, method_type
from ...config import CALLBACKS, DUMMY_VARIABLES, IGNORED_ARGUMENT_NAMES
from ...dunder_methods import SPECIAL_METHODS
from ...scopes import body
from .definitions import class_ancestors, is_method
from .inference import binding_of, calls_locals_after, first_qualified_name, in_type_checking_block, is_overload_stub

SPECIAL_OBJ = re.compile("^_{2}[a-z]+_{2}$")
PROTOCOLS = frozenset({"typing.Protocol", "typing_extensions.Protocol"})
SINGLEDISPATCH = frozenset({"functools.singledispatch", "singledispatch.singledispatch"})
DATACLASS_DECORATORS = frozenset({"dataclasses.dataclass"})


def leave_function(checker, node, not_consumed):
    """Report the function's unused variables and arguments."""
    scopes = checker.scopes
    statements = body(node)
    if len(statements) == 1 and isinstance(statements[0], ast.Raise):
        return
    if is_method(scopes, node) and is_abstract(node, _decorator_names(scopes, node)):
        return
    global_names = _declared_names(scopes, node, ast.Global)
    nonlocal_names = _declared_names(scopes, node, ast.Nonlocal)
    comprehension_targets = set()
    for comprehension in scopes.nodes_of_class(node, COMPREHENSIONS):
        for generator in comprehension.generators:
            comprehension_targets.update(_assigned_names(generator.target))
    for name, statements in not_consumed.items():
        _check_is_unused(checker, name, node, statements[0], global_names, nonlocal_names, comprehension_targets)


def _declared_names(scopes, node, kind):
    return {name for statement in scopes.nodes_of_class(node, kind) for name in statement.names}


def _assigned_names(target):
    if isinstance(target, ast.Name):
        yield target.id
    elif isinstance(target, (ast.Tuple, ast.List, ast.Set)):
        for element in target.elts:
            yield from _assigned_names(element)


def is_name_ignored(scopes, stmt, name):
    argument = isinstance(stmt, ast.arguments) or (isinstance(stmt, ast.arg)
                                                   and isinstance(scopes.parent(stmt), ast.arguments))
    return (IGNORED_ARGUMENT_NAMES if argument else DUMMY_VARIABLES).match(name)


def _check_is_unused(checker, name, node, stmt, global_names, nonlocal_names, comprehension_targets):
    scopes = checker.scopes
    if is_name_ignored(scopes, stmt, name):
        return
    if isinstance(stmt, (ast.Global, ast.Import, ast.ImportFrom)) and global_names and any(
            (alias.asname or alias.name) in global_names for alias in stmt.names):
        return
    if name in comprehension_targets or name in checker.type_annotation_names:
        return
    argnames = [argument.arg for argument in all_arguments(node)]
    if name in argnames:
        klass = scopes.parent(node)
        if node.name == "__new__" and isinstance(klass, ast.ClassDef) and (any(
                isinstance(init, FUNCTIONS) for init in scopes.locals(klass).get("__init__", ()))
                or _generates_init(scopes, klass)):
            return
        _check_unused_argument(checker, name, node, stmt, argnames, nonlocal_names)
        return
    if isinstance(scopes.parent(stmt), (ast.Assign, ast.AnnAssign, ast.Tuple, ast.For)) and name in nonlocal_names:
        return
    if calls_locals_after(scopes, stmt, scopes.scope(node)):
        return
    if isinstance(stmt, (ast.Import, ast.ImportFrom)):
        aliases = stmt.names
        alias = next((a for a in aliases if name in (a.name, a.asname)), None) if len(aliases) > 1 else aliases[0]
        checker.add("unused-import", stmt, _unused_import_text(stmt, alias, name))
        return
    if isinstance(stmt, FUNCTIONS) and stmt.decorator_list:
        return
    if is_overload_stub(scopes, node):
        return
    handler = scopes.parent(stmt)
    if isinstance(handler, ast.ExceptHandler) and stmt is scopes.name_node(handler) and any(
            n.id == name and type(n.ctx) is ast.Load for n in scopes.nodes_of_class(handler, ast.Name)):
        return
    checker.add("unused-variable", stmt, name)


def _unused_import_text(stmt, alias, name):
    if alias is not None:
        name = alias.asname or alias.name
    if alias is not None and alias.asname is not None:
        if isinstance(stmt, ast.Import):
            return f"{alias.name} imported as {alias.asname}"
        return f"{alias.name} imported from {stmt.module or ''} as {alias.asname}"
    if isinstance(stmt, ast.Import):
        return f"import {name}"
    return f"{name} imported from {stmt.module or ''}"


def _generates_init(scopes, klass):
    """True for a dataclass, which gets an `__init__` from astroid's dataclass support."""
    for decorator in klass.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        if first_qualified_name(scopes, call.func if call else decorator) in DATACLASS_DECORATORS:
            return not (call and any(k.arg == "init" and isinstance(k.value, ast.Constant) and k.value.value is False
                                     for k in call.keywords))
    return False


def _check_unused_argument(checker, name, node, stmt, argnames, nonlocal_names):
    scopes = checker.scopes
    klass = scopes.frame(scopes.parent(node))
    if is_method(scopes, node):
        if method_type(node, scopes.module) != "staticmethod" and name == argnames[0]:
            return
        overridden = _overridden_method(checker, klass, node.name)
        if overridden is not None and name in [a.arg for a in all_arguments(overridden)]:
            return
        if node.name in SPECIAL_METHODS and node.name not in ("__init__", "__new__"):
            return
    if any(node.name.startswith(callback) or node.name.endswith(callback) for callback in CALLBACKS):
        return
    if _registered_in_singledispatch(scopes, node) or is_overload_stub(scopes, node):
        return
    if isinstance(klass, ast.ClassDef) and _is_protocol(scopes, klass):
        return
    if name in nonlocal_names:
        return
    checker.add("unused-argument", stmt, name)


def _overridden_method(checker, klass, name):
    """The method of the first ancestor class in the file that defines `name`, if it is a function."""
    for ancestor in class_ancestors(checker.scopes, klass):
        definitions = checker.scopes.locals(ancestor).get(name)
        if definitions:
            return definitions[0] if isinstance(definitions[0], FUNCTIONS) else None
    return None


def _registered_in_singledispatch(scopes, node):
    for decorator in node.decorator_list:
        func = decorator.func if isinstance(decorator, ast.Call) else decorator
        if not (isinstance(func, ast.Attribute) and func.attr == "register" and isinstance(func.value, ast.Name)):
            continue
        function = binding_of(scopes, func.value)
        if isinstance(function, FUNCTIONS):
            return any(first_qualified_name(scopes, d.func if isinstance(d, ast.Call) else d) in SINGLEDISPATCH
                       for d in function.decorator_list)
    return False


def _is_protocol(scopes, klass):
    return any(first_qualified_name(scopes, base.value if isinstance(base, ast.Subscript) else base) in PROTOCOLS
               for base in klass.bases)


def check_imports(checker, not_consumed):
    """Report the module's unused imports, with the names of a wildcard import grouped in one message."""
    scopes = checker.scopes
    checked = set()
    unused_wildcards = defaultdict(list)
    for name, stmt in _fix_dot_imports(scopes, not_consumed):
        for alias in stmt.names:
            imported_name = alias.name
            real_name = name if imported_name == "*" else imported_name
            as_name = alias.asname
            if real_name in checked or name not in (real_name, as_name):
                continue
            checked.add(real_name)
            annotation_names = checker.type_annotation_names
            if imported_name in annotation_names or as_name in annotation_names or (
                    as_name and DUMMY_VARIABLES.match(as_name)):
                continue
            if isinstance(stmt, ast.Import) or not stmt.module:
                if isinstance(stmt, ast.ImportFrom) and SPECIAL_OBJ.search(imported_name):
                    continue
                text = f"import {imported_name}" if as_name is None else f"{imported_name} imported as {as_name}"
                if not in_type_checking_block(scopes, stmt):
                    checker.add("unused-import", stmt, text)
            elif stmt.module != "__future__":
                if SPECIAL_OBJ.search(imported_name):
                    continue
                if imported_name == "*":
                    unused_wildcards[(stmt.module, stmt)].append(name)
                    continue
                text = f"{imported_name} imported from {stmt.module}"
                if as_name is not None:
                    text += f" as {as_name}"
                if not in_type_checking_block(scopes, stmt):
                    checker.add("unused-import", stmt, text)
    for (module_name, stmt), names in unused_wildcards.items():
        text = names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"
        checker.add("unused-wildcard-import", stmt, (text, module_name))


def _fix_dot_imports(scopes, not_consumed):
    """The unused imports by full name: 'xml' becomes 'xml.etree' for `import xml.etree`."""
    names = {}
    for name, stmts in not_consumed.items():
        if any(isinstance(stmt, ast.Name) and isinstance(scopes.assign_type(stmt), ast.AugAssign) for stmt in stmts):
            continue
        for stmt in stmts:
            if not isinstance(stmt, (ast.Import, ast.ImportFrom)):
                continue
            for alias in stmt.names:
                if alias.name == "*":
                    second_name = name
                elif (alias.name.startswith(name) and "." in alias.name) or name in (alias.name, alias.asname):
                    second_name = alias.name
                else:
                    second_name = None
                if second_name and second_name not in names:
                    names[second_name] = stmt
    return sorted(names.items(), key=lambda item: item[1].lineno)


def check_metaclasses(checker, node):
    """Mark the names used by `metaclass=` as used. The walk doesn't visit them."""
    consumed = []
    for child in checker.scopes.children(node):
        if isinstance(child, ast.ClassDef):
            consumed.extend(_class_metaclass(checker, child, node))
    for consumer, name, found in consumed:
        if name in consumer.to_consume:
            consumer.mark_as_consumed(name, found)


def _class_metaclass(checker, klass, parent_node):
    metaclass = next((keyword.value for keyword in klass.keywords if keyword.arg == "metaclass"), None)
    if metaclass is None:
        return []
    scopes = checker.scopes
    root = metaclass.func if isinstance(metaclass, ast.Call) else metaclass
    while isinstance(root, ast.Attribute) and not isinstance(metaclass, ast.Call):
        root = root.value
    name = root.id if isinstance(root, ast.Name) else ""
    if not name:
        return []
    consumed = []
    found = False
    for consumer in reversed(checker.to_consume):
        found_nodes = consumer.to_consume.get(name, [])
        for found_node in found_nodes:
            line = scopes.lineno(found_node)
            if line is None or line <= klass.lineno:
                consumed.append((consumer, name, found_nodes))
                found = True
                break
    for found_node in scopes.locals(parent_node).get(name, []):
        line = scopes.lineno(found_node)
        if line is None or line <= klass.lineno:
            found = True
            break
    if not found and not checker.lookup(root)[1]:
        checker.add("undefined-variable", klass, name)
    return consumed


def check_global(checker, node):
    """global-variable-not-assigned: a `global` statement for a name the function never assigns or deletes."""
    scopes = checker.scopes
    if isinstance(scopes.frame(node), ast.Module):
        return
    module_locals = scopes.locals(scopes.root)
    for name in node.names:
        imported = any(isinstance(local, (ast.Import, ast.ImportFrom)) for local in module_locals.get(name, ()))
        if not imported and not _assigned_after(checker, node, name) and not _deleted_after(checker, node, name):
            checker.add("global-variable-not-assigned", node, name)


def _assigned_after(checker, node, name):
    scopes = checker.scopes
    scope = scopes.scope(node)
    for candidate in scopes.nodes_of_class(scope, (ast.Name, ast.arg, *FUNCTIONS, ast.ClassDef)):
        if isinstance(candidate, ast.Name) and type(candidate.ctx) is not ast.Store:
            continue
        candidate_name = candidate.arg if isinstance(candidate, ast.arg) else getattr(candidate, "name", None)
        if isinstance(candidate, ast.Name):
            candidate_name = candidate.id
        if candidate_name != name or scopes.lineno(candidate) <= node.lineno:
            continue
        owner = scopes.parent(candidate) if isinstance(candidate, (*FUNCTIONS, ast.ClassDef)) else candidate
        if scopes.scope(owner) is scope:
            return True
    return False


def _deleted_after(checker, node, name):
    scopes = checker.scopes
    return any(isinstance(target, ast.Name) and target.id == name and target.lineno > node.lineno
               for delete in scopes.nodes_of_class(scopes.scope(node), ast.Delete) for target in delete.targets)


def _decorator_names(scopes, function):
    return [first_qualified_name(scopes, decorator) for decorator in function.decorator_list]
