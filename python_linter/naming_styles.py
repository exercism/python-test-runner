# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/name_checker/checker.py and naming_style.py. See NOTICE.

"""The naming styles, and which kind of name a module-level assignment makes."""
import ast
import re

from .astutils import FUNCTIONS, LOOPS, ancestors, enclosing, frame_of
from .config import NAMING_STYLES, PROPERTY_CLASSES
from .lookup import are_exclusive
from .names import local_bindings, qualified_name
from .values.inference import infer

SNAKE_CASE = re.compile(r"([^\W\dA-Z][^\WA-Z]*|_[^\WA-Z]*|__[^\WA-Z\d_][^\WA-Z]+__)$")
SNAKE_CASE_MODULE = re.compile(r"[^\W\dA-Z][^\WA-Z]*$")
UPPER_CASE = re.compile(r"([^\W\da-z][^\Wa-z]*|__.*__)$")
PASCAL_CASE = re.compile(r"[^\W\da-z][^\W_]*$")
ANY = re.compile(".*")
STYLE_PATTERNS = {"snake_case": SNAKE_CASE, "UPPER_CASE": UPPER_CASE, "PascalCase": PASCAL_CASE, "any": ANY}
# Pylint's snake_case style has its own pattern for module names and comprehension variables.
KIND_PATTERNS = {("snake_case", "module"): SNAKE_CASE_MODULE, ("snake_case", "inlinevar"): SNAKE_CASE_MODULE}
PREDEFINED_PATTERNS = {
    "typevar": re.compile(r"^_{0,2}(?!T[A-Z])(?:[A-Z]+|(?:[A-Z]+[a-z0-9]+)+(?:T)?(?<!Type))(?:_co(?:ntra)?)?$"),
    "paramspec": re.compile(r"^_{0,2}(?:[A-Z]+|(?:[A-Z]+[a-z0-9]+)+(?:P)?(?<!Type))$"),
    "typevartuple": re.compile(r"^_{0,2}(?:[A-Z]+|(?:[A-Z]+[a-z0-9]+)+(?:Ts)?(?<!Type))$"),
    "typealias": re.compile(r"^_{0,2}(?!T[A-Z]|Type)[A-Z]+[a-z0-9]+(?:[A-Z][a-z0-9]+)*$"),
}
STYLES = {
    **{kind: (style, KIND_PATTERNS.get((style, kind), STYLE_PATTERNS[style])) for kind, style in NAMING_STYLES.items()},
    **{kind: ("predefined", pattern) for kind, pattern in PREDEFINED_PATTERNS.items()},
}
HINTS = {kind: (pattern, f"{style} naming style ({pattern.pattern!r} pattern)")
         for kind, (style, pattern) in STYLES.items()}
HUMAN_READABLE = {
    "module": "module", "const": "constant", "class": "class", "function": "function", "method": "method",
    "attr": "attribute", "argument": "argument", "variable": "variable", "class_attribute": "class attribute",
    "class_const": "class constant", "inlinevar": "inline iteration", "typevar": "type variable",
    "paramspec": "parameter specification variable", "typevartuple": "type variable tuple",
    "typealias": "type alias",
}
CONST = "const"
VARIABLE = "variable"
# The analyzer's image has no typing_extensions, so Pylint can't tell what its names are.
TYPE_VARIABLES = {"typing.TypeVar": "typevar", "typing.ParamSpec": "paramspec", "typing.TypeVarTuple": "typevartuple"}
UNIONS = frozenset({"typing.Union"})
IMPORT_ERRORS = frozenset({"ImportError", "ModuleNotFoundError"})
ASSIGNMENTS = (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.For, ast.AsyncFor, ast.With, ast.AsyncWith,
               ast.comprehension, ast.NamedExpr, ast.TypeAlias)


def style_hint(name_type):
    """The pattern that names of this kind must match, and the hint that the message gives."""
    return HINTS[name_type]


def assignment_of(name):
    """The statement or expression that binds a Name: an Assign, For, With, comprehension and so on."""
    node = name.parent
    while not isinstance(node, ASSIGNMENTS):
        if isinstance(node, ast.withitem):
            return node.parent
        node = node.parent
    return node


def module_level_name_type(name, statement, module):
    """(name type, name, disallowed only) for a name assigned at module level, or None if Pylint skips it."""
    if not isinstance(statement, (ast.Assign, ast.AnnAssign)):
        return None
    if isinstance(statement, ast.AnnAssign) and is_type_alias_annotation(statement.annotation, module):
        return "typealias", name.id, False
    value = statement.value
    if isinstance(statement, ast.Assign) and isinstance(statement.targets[0], ast.Name) and name.parent is statement:
        kind = _type_variable_kind(value, module) or ("typealias" if _is_union(value, module) else None)
        if kind:
            return kind, statement.targets[0].id, False
    if isinstance(name.parent, ast.Tuple) and isinstance(value, ast.Tuple):
        index = _tuple_index(name)
        if index < len(value.elts):
            kind = _type_variable_kind(value.elts[index], module)
            return (kind, name.id, False) if kind else None
    inferred = infer(value, module) if value is not None else None
    if inferred is None:
        return None
    if inferred.kind == "class":
        return "class", name.id, False
    redefines = redefines_import(name, name.id)
    if (not redefines and inferred.kind not in ("function", "lambda")
            and not _reassigned_in_scope(name, module) and enclosing(name, *LOOPS) is None):
        if _meets_exception_for_non_consts(inferred, name.id):
            return None
        return (_main_block_type(name.id) if in_dunder_main_block(name) else CONST), name.id, False
    if _any_uninferable(name, module) and UPPER_CASE.match(name.id):
        return None
    name_type = VARIABLE
    others = local_bindings(module.tree, module).get(name.id, [])
    if len(others) > 1 and all(are_exclusive(first, second) for index, first in enumerate(others)
                               for second in others[index + 1:]):
        name_type = CONST
    if _meets_exception_for_non_consts(inferred, name.id):
        return None
    if name_type == CONST and in_dunder_main_block(name):
        name_type = _main_block_type(name.id)
    return name_type, name.id, redefines


def is_type_alias_annotation(annotation, module):
    return qualified_name(annotation, module) == "typing.TypeAlias"


def is_final(node):
    """True for an assignment annotated with Final or Final[...]."""
    return isinstance(node.parent, ast.AnnAssign) and _annotated_with(node.parent.annotation, "Final")


def is_class_variable_final(node):
    """True for an assignment annotated with ClassVar[Final] or ClassVar[Final[...]]."""
    if not isinstance(node.parent, ast.AnnAssign) or not _annotated_with(node.parent.annotation, "ClassVar"):
        return False
    annotation = node.parent.annotation
    return isinstance(annotation, ast.Subscript) and _annotated_with(annotation.slice, "Final")


def _annotated_with(annotation, typing_name):
    if isinstance(annotation, ast.Subscript):
        annotation = annotation.value
    return (isinstance(annotation, ast.Name) and annotation.id == typing_name
            or isinstance(annotation, ast.Attribute) and annotation.attr == typing_name)


def is_property(function, module):
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Attribute) and decorator.attr in ("setter", "deleter"):
            return True
    for decorator in function.decorator_list:
        if isinstance(decorator, ast.Name):
            inferred = infer(decorator, module)
            if inferred and inferred.kind == "class" and inferred.value is property:
                return True
        if isinstance(decorator, (ast.Name, ast.Attribute)) and qualified_name(decorator, module) in PROPERTY_CLASSES:
            return True
    return False


def enum_member_names(class_node):
    names = set()
    for statement in class_node.body:
        if isinstance(statement, ast.Assign) and not isinstance(statement.targets[0], ast.Tuple):
            names.update(target.id for target in statement.targets if isinstance(target, ast.Name))
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            if isinstance(statement.target, ast.Name):
                names.add(statement.target.id)
    names.discard("_ignore_")
    return names


def redefines_import(node, name):
    """True for a name assigned in an `except ImportError` handler, that an import in the `try` also binds."""
    handler = enclosing(node, ast.ExceptHandler)
    if handler is None or not _catches_import_error(handler):
        return False
    for statement in ast.walk(handler.parent):
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            for alias in statement.names:
                if (alias.asname or alias.name) == name:
                    return True
    return False


def is_dunder_main_test(test):
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    operands = (test.left, test.comparators[0])
    return (any(isinstance(operand, ast.Name) and operand.id == "__name__" for operand in operands)
            and any(isinstance(operand, ast.Constant) and operand.value == "__main__" for operand in operands))


def in_dunder_main_block(node):
    child = node
    for parent in ancestors(node):
        if isinstance(parent, ast.Module):
            return False
        if isinstance(parent, ast.If) and is_dunder_main_test(parent.test) and any(
                statement is child for statement in parent.body):
            return True
        child = parent
    return False


def _meets_exception_for_non_consts(inferred, name):
    return inferred.kind != "const" and SNAKE_CASE.match(name) is not None


def _main_block_type(name):
    return CONST if UPPER_CASE.match(name) else VARIABLE


def _reassigned_in_scope(name, module):
    """True if the module's own code binds the name on another line. A `global` in a function doesn't count."""
    for node in local_bindings(module.tree, module).get(name.id, []):
        if isinstance(node, (ast.Name, *FUNCTIONS, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            if node.lineno != name.lineno and frame_of(node) is module.tree:
                return True
    return False


def _any_uninferable(name, module):
    for node in local_bindings(module.tree, module).get(name.id, []):
        if isinstance(node, ast.Name):
            statement = assignment_of(node)
            value = statement.value if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) else None
            if value is None or infer(value, module) is None:
                return True
    return False


def _tuple_index(name):
    return next(index for index, element in enumerate(name.parent.elts) if element is name)


def _type_variable_kind(value, module):
    if isinstance(value, ast.Call):
        return TYPE_VARIABLES.get(qualified_name(value.func, module))
    return None


def _is_union(value, module):
    """True for `Union[...]`, or for `A | B` where both sides are classes or unions."""
    if isinstance(value, ast.Subscript):
        return qualified_name(value.value, module) in UNIONS
    inferred = infer(value, module)
    return inferred is not None and inferred.kind == "union"


def _catches_import_error(handler):
    caught = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any(isinstance(error, ast.Name) and error.id in IMPORT_ERRORS for error in caught)
