# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/imports.py. See NOTICE.

"""Imports that are repeated, nested, combined on one line, wildcards, or of the module itself."""
import ast
from collections import Counter

from ..astutils import frame_of, scope_of
from ..lookup import are_exclusive
from ..registry import on


@on(ast.Import)
def multiple_imports(node, module):
    if len(node.names) >= 2:
        yield "multiple-imports", node, ", ".join(alias.name for alias in node.names)


@on(ast.ImportFrom)
def wildcard_import(node, module):
    if module.name == "__init__":
        return
    for alias in node.names:
        if alias.name == "*":
            yield "wildcard-import", node, module_name(node)


@on(ast.Import, ast.ImportFrom)
def import_outside_toplevel(node, module):
    if isinstance(scope_of(node), ast.Module):
        return
    if isinstance(node, ast.ImportFrom):
        names = [f"{module_name(node)}.{alias.name}" for alias in node.names]
    else:
        names = [alias.name for alias in node.names]
    yield "import-outside-toplevel", node, ", ".join(names)


@on(ast.Import, ast.ImportFrom)
def import_self(node, module):
    """Imports of the file's own module, which Python finds next to the file."""
    if module.name == "__init__":
        return
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name == module.name:
                yield "import-self", node, None
    elif not node.level and node.module == module.name:
        for _ in node.names:
            yield "import-self", node, None


@on(ast.ImportFrom)
def reimported_on_same_line(node, module):
    for name, count in Counter(alias.name for alias in node.names).items():
        if count > 1:
            yield "reimported", node, (name, node.lineno)


@on(ast.Import, ast.ImportFrom)
def reimported(node, module):
    """Imports of a name that an earlier import in the same function, class or module already imported."""
    frame = frame_of(node)
    if isinstance(node, ast.ImportFrom):
        base, level = module_name(node), node.level or None
    else:
        base, level = None, None
    contexts = [(frame, level)]
    if frame is not module.tree:
        contexts.append((module.tree, None))
    for context, context_level in contexts:
        for alias in node.names:
            first, message = first_import(node, context, alias.name, base, context_level, alias.asname)
            if message == "reimported":
                yield "reimported", node, (alias.name, first.lineno)


def first_import(node, context, name, base, level, alias):
    """The earlier import of `name` in the context's own statements, and the message it gives, or (None, None)."""
    fullname = f"{base}.{name}" if base else name
    scope = scope_of(node)
    for first in context.body:
        if first is node or not isinstance(first, (ast.Import, ast.ImportFrom)):
            continue
        if scope_of(first) is scope and first.lineno > node.lineno:
            continue
        message = clash(first, fullname, name, level, alias)
        if message:
            return (first, message) if not are_exclusive(first, node) else (None, None)
    return None, None


def clash(first, fullname, name, level, alias):
    """'reimported' or 'shadowed-import' if the earlier import `first` already binds the name, else None."""
    if isinstance(first, ast.Import):
        if any(fullname == imported.name for imported in first.names):
            return "reimported"
        if any(not imported.asname and imported.name == alias for imported in first.names):
            return "shadowed-import"
        return None
    if level != (first.level or None):
        return None
    first_module = module_name(first)
    for imported in first.names:
        if fullname == f"{first_module}.{imported.name}":
            return "reimported"
        if name != "*" and name == imported.name and not (alias or imported.asname):
            return "reimported"
        if not imported.asname and imported.name == alias:
            return "shadowed-import"
    return None


def module_name(node):
    """The module named by a `from` import, without its leading dots, as Pylint gives it."""
    return node.module or ""
