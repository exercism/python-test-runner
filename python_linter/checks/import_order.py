# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/imports.py and pylint/checkers/utils.py. See NOTICE.

"""Module-level imports that come after other code, or that split one package's imports apart."""
import ast
import sys

from ..astutils import docstring_node, dotted_name, scope_of
from ..registry import on

# Pylint asks isort where a module belongs. Isort also counts these modules, removed from recent Pythons, as standard.
REMOVED_STANDARD_MODULES = frozenset({
    "aifc", "annotationlib", "asynchat", "asyncore", "audioop", "binhex", "cgi", "cgitb", "chunk", "compression",
    "crypt", "distutils", "dummy_threading", "formatter", "fpectl", "imghdr", "imp", "lib2to3", "macpath",
    "mailcap", "msilib", "nis", "nntplib", "ossaudiodev", "parser", "pipes", "profiling", "smtpd", "sndhdr",
    "spwd", "sre", "sunau", "symbol", "telnetlib", "test", "uu", "xdrlib",
})
STANDARD_MODULES = frozenset(sys.stdlib_module_names) | REMOVED_STANDARD_MODULES

# Pylint counts these module-level statements as code that imports must come before.
CODE_BEFORE_IMPORTS = (ast.Expr, ast.Assign, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.For, ast.While)
GUARD_ATTRIBUTES = frozenset({"sys.version_info", "os.name", "sys.platform"})
SIX_GUARDS = frozenset({"six.PY2", "six.PY3"})


@on(ast.Module)
def wrong_import_position(node, module):
    code = []
    for statement in node.body:
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            if not code:
                continue
            if module.suppressions.disables("wrong-import-position", code[-1].lineno):
                continue
            text = ast.unparse(statement)
            # Pylint checks `import a, b` once for each name, so it reports it twice.
            for _ in statement.names if isinstance(statement, ast.Import) else (None,):
                yield "wrong-import-position", statement, text
        elif is_code_before_imports(statement, node):
            code.append(statement)


def is_code_before_imports(statement, tree):
    if not isinstance(statement, CODE_BEFORE_IMPORTS):
        return False
    if isinstance(statement, ast.Assign):
        return not all(isinstance(target, ast.Name) and is_dunder(target.id) for target in statement.targets)
    return not (isinstance(statement, ast.Expr) and statement.value is docstring_node(tree))


@on(ast.Module)
def ungrouped_imports(node, module):
    """Imports from a package that come after imports from other packages, when an earlier one was from it too."""
    imports = list(module_level_imports(module))
    if not imports:
        return
    standard = [item for item in imports if item[1] in STANDARD_MODULES]
    local = [item for item in imports if item[1] == ""]
    other = [item for item in imports if item[1] and item[1] not in STANDARD_MODULES]
    met = {ast.Import: set(), ast.ImportFrom: set()}
    current = None
    for statement, package in standard + other + local:
        seen = met[type(statement)]
        if current and current != package and package in seen and not is_guarded(statement, module):
            yield "ungrouped-imports", statement, package
        current = package
        if module.suppressions.disables("ungrouped-imports", statement.lineno):
            continue
        seen.add(package)


def module_level_imports(module):
    """Each module-level import and its package, in source order, as Pylint records them.

    Pylint records `import a, b` once per name. For a name that isn't standard library, it can't find
    the module, so it records the first name's package again: `import socket, six` records socket twice.
    A relative import records an empty package.
    """
    statements = sorted((statement for statement in module.of_type(ast.Import, ast.ImportFrom)
                         if isinstance(scope_of(statement), ast.Module)),
                        key=lambda statement: (statement.lineno, statement.col_offset))
    for statement in statements:
        if isinstance(statement, ast.ImportFrom):
            yield statement, "" if statement.level else top_package(statement.module or "")
            continue
        first = top_package(statement.names[0].name)
        for alias in statement.names:
            package = top_package(alias.name)
            yield statement, package if package in STANDARD_MODULES else first


def is_guarded(statement, module):
    """True if the import is under `if TYPE_CHECKING:`, or directly under a Python version or platform check."""
    if in_type_checking_block(statement, module):
        return True
    parent = statement.parent
    if not isinstance(parent, ast.If):
        return False
    test = parent.test
    if isinstance(test, ast.Compare):
        value = test.left.value if isinstance(test.left, ast.Subscript) else test.left
        return isinstance(value, ast.Attribute) and dotted_name(value) in GUARD_ATTRIBUTES
    return isinstance(test, ast.Attribute) and dotted_name(test) in SIX_GUARDS


def in_type_checking_block(statement, module):
    node = statement.parent
    while node is not None:
        if isinstance(node, ast.If) and is_type_checking(node.test, module):
            return True
        node = node.parent
    return False


def is_type_checking(test, module):
    if isinstance(test, ast.Name) and test.id == "TYPE_CHECKING":
        return any(statement.module == "typing" and any(alias.name == "TYPE_CHECKING" for alias in statement.names)
                   for statement in module.of_type(ast.ImportFrom))
    return isinstance(test, ast.Attribute) and dotted_name(test) == "typing.TYPE_CHECKING"


def top_package(name):
    return name.partition(".")[0]


def is_dunder(name):
    return name.startswith("__") and name.endswith("__")
