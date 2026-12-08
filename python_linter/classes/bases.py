# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/classes/class_checker.py, and adapted from astroid's ClassDef
# (LGPL-2.1-or-later, https://github.com/pylint-dev/astroid). See NOTICE.

"""What a class's bases and ancestors are, read from the syntax of one file."""
import ast
import builtins
import sys
from collections import defaultdict

from ..astutils import block_of, scope_of
from ..module import per_file
from ..names import meaning, name_values, qualified_name, refers_to_builtin, resolve

ENUM_BASES = frozenset({"enum.Enum", "enum.IntEnum", "enum.StrEnum", "enum.Flag", "enum.IntFlag", "enum.ReprEnum"})
TYPED_BASES = frozenset({"typing.NamedTuple", "typing.TypedDict"})
# Standard library classes that give their subclasses no public methods.
EMPTY_BASES = frozenset(
    f"{module}.{name}"
    for module in ("typing", "collections.abc")
    for name in ("Hashable", "Awaitable", "AsyncIterable", "AsyncIterator", "Iterable", "Iterator", "Reversible",
                 "Sized", "Container", "Collection", "Callable")
) | {"abc.ABC", "typing.Protocol", "typing.Generic"}
# A base this file can't name, such as `namedtuple("Point", "x y")`, which Pylint can infer.
UNKNOWN = "?"
MAX_DEPTH = 8
BUILTIN_CLASSES = {name: value for name, value in vars(builtins).items() if isinstance(value, type)}
STANDARD_MODULES = frozenset(sys.stdlib_module_names) | {"builtins"}


def resolve_base(expression, module, context):
    """What a base class expression refers to.

    Returns a ClassDef from this file, the qualified name of a builtin or standard library class
    ('builtins.dict', 'enum.Enum'), or None if Pylint can't resolve it either (an undefined name,
    a class defined later, or a module that isn't in the standard library).
    `context` is the statement that uses the expression.
    """
    if isinstance(expression, ast.Subscript):
        expression = expression.value
    if isinstance(expression, ast.Name):
        found = local_class(expression.id, context, module)
        if found is not None:
            return UNKNOWN if found and _has_alternatives(found, module) else found or None
        name = qualified_name(expression, module)
        if name is None or (name.startswith("builtins.") and name.removeprefix("builtins.") not in BUILTIN_CLASSES):
            return None
        return _standard(name)
    if isinstance(expression, ast.Call):
        return UNKNOWN
    name = qualified_name(expression, module)
    return _standard(name) if name else None


def local_class(name, context, module):
    """The class called `name` that is visible from `context`.

    Returns the ClassDef, False if the name is a class of this file defined after `context` in the
    same scope, or None if no class of that name is visible.
    """
    candidates = _classes_by_name(module).get(name)
    if not candidates:
        return None
    first = True
    scope = scope_of(context)
    while scope is not None:
        if first or not isinstance(scope, ast.ClassDef):
            here = [candidate for candidate in candidates if scope_of(candidate) is scope]
            if here:
                if not first:
                    return here[-1]
                before = [candidate for candidate in here if candidate.lineno < context.lineno]
                return before[-1] if before else False
        first = False
        scope = scope_of(scope)
    return None


def _has_alternatives(klass, module):
    """True if another class of the same name in the same scope is defined in another block, such as an `else`."""
    block, scope = block_of(klass), scope_of(klass)
    others = _classes_by_name(module)[klass.name]
    return any(block_of(other) is not block and scope_of(other) is scope for other in others)


def ancestors(klass, module):
    """Every base class, depth first, each once. Bases that can't be resolved are left out."""
    seen = {klass}
    stack = [klass]
    found = []
    while stack:
        current = stack.pop()
        new = []
        for base in direct_bases(current, module):
            if base in seen:
                continue
            seen.add(base)
            found.append(base)
            if isinstance(base, ast.ClassDef):
                new.append(base)
        stack.extend(reversed(new))
    return found


def method_resolution_order(klass, module):
    """The class's bases in Python's method resolution order, or in `ancestors` order if they have none."""
    try:
        return _linearize(klass, module, set())[1:]
    except ValueError:
        return ancestors(klass, module)


def _linearize(klass, module, visiting):
    if not isinstance(klass, ast.ClassDef):
        return [klass] if klass == "builtins.object" else [klass, "builtins.object"]
    if klass in visiting:
        raise ValueError("circular bases")
    visiting = visiting | {klass}
    bases = direct_bases(klass, module)
    sequences = [_linearize(base, module, visiting) for base in bases] + [list(bases)]
    order = [klass]
    while any(sequences):
        sequences = [sequence for sequence in sequences if sequence]
        head = next((sequence[0] for sequence in sequences
                     if not any(sequence[0] in other[1:] for other in sequences)), None)
        if head is None:
            raise ValueError("inconsistent method resolution order")
        order.append(head)
        sequences = [sequence[1:] if sequence[0] == head else sequence for sequence in sequences]
    return order


def direct_bases(klass, module):
    """The resolved bases of a class. A class with no bases has 'builtins.object'."""
    if not klass.bases:
        return ["builtins.object"]
    return [base for base in (resolve_base(base, module, klass) for base in klass.bases) if base is not None]


def class_type(klass, module, seen=None):
    """'class', 'exception' or 'metaclass' as astroid decides it, or None if a base outside the file decides it."""
    if is_metaclass(klass, module):
        return "metaclass"
    if klass.name.endswith("Exception"):
        return "exception"
    seen = seen or {klass}
    for base in direct_bases(klass, module):
        if isinstance(base, ast.ClassDef):
            if base in seen:
                continue
            seen.add(base)
            kind = class_type(base, module, seen)
            if kind is None or kind == "exception":
                return kind
        elif runtime_class(base) is not None:
            if issubclass(runtime_class(base), BaseException):
                return "exception"
        elif base not in ENUM_BASES | TYPED_BASES | EMPTY_BASES:
            return None
    return "class"


def is_metaclass(klass, module, seen=None):
    if klass.name == "type":
        return True
    seen = seen or {klass}
    for base in direct_bases(klass, module):
        if isinstance(base, ast.ClassDef):
            if base not in seen:
                seen.add(base)
                if is_metaclass(base, module, seen):
                    return True
        elif runtime_class(base) is not None and issubclass(runtime_class(base), type):
            return True
    return False


def runtime_class(name):
    """The builtin class for a qualified name such as 'builtins.dict', or None."""
    module_name, _, attribute = name.rpartition(".")
    return BUILTIN_CLASSES.get(attribute) if module_name == "builtins" else None


def _standard(name):
    """The name if it belongs to the standard library, which Pylint can import, else None."""
    return name if name.split(".")[0] in STANDARD_MODULES else None


@per_file
def _classes_by_name(module):
    """Each class name in the file, with the classes of that name in source order."""
    found = defaultdict(list)
    for node in sorted(module.of_type(ast.ClassDef), key=lambda node: node.lineno):
        found[node.name].append(node)
    return found


def class_named(node, module):
    """The class defined in the file that a Name refers to, or None."""
    values = name_values(node, module) if isinstance(node, ast.Name) else None
    return values[0] if values and len(values) == 1 and isinstance(values[0], ast.ClassDef) else None


def class_ancestors(class_node, module, seen=None):
    """The qualified names of a class's bases, and those of its bases defined in the file, recursively."""
    seen = seen if seen is not None else set()
    names = set()
    for base in class_node.bases:
        resolved = meaning(base, module)
        if isinstance(resolved, ast.ClassDef):
            if resolved not in seen:
                seen.add(resolved)
                names.add(resolved.name)
                names |= class_ancestors(resolved, module, seen)
        elif isinstance(resolved, str):
            names.add(resolved)
    return names


def lineage(cls, module):
    """The class and its bases, each a ClassDef from this file or a builtin type. None if a base is unknown."""
    found, pending = [], [cls]
    while pending:
        klass = pending.pop(0)
        if any(klass is seen for seen in found):
            continue
        found.append(klass)
        if isinstance(klass, type):
            continue
        if len(found) > MAX_DEPTH:
            return None
        for base in klass.bases:
            builtin = getattr(builtins, base.id) if refers_to_builtin(base, module) else None
            if isinstance(builtin, type):
                pending.append(builtin)
                continue
            resolved = resolve(base, module)
            if not isinstance(resolved, ast.ClassDef) or resolved is cls:
                return None
            pending.append(resolved)
    return found
