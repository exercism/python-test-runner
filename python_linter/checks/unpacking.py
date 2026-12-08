# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py and pylint/checkers/utils.py. See NOTICE.

"""Unpacking a sequence into the wrong number of names."""
import ast

from ..astutils import FUNCTIONS, block_of, dotted_name, is_method, scope_of, source, walk_scope
from ..names import binding_scope, is_builtin_call, local_bindings, reaching_bindings, scope_bindings
from ..registry import on
from ..values.inference import BINARY, infer

SEQUENCES = (ast.Tuple, ast.List, ast.Set)
ABSTRACT_BASES = frozenset({"ABC", "abc.ABC", "Protocol", "typing.Protocol", "typing_extensions.Protocol"})
ABSTRACT_METACLASSES = frozenset({"ABCMeta", "abc.ABCMeta"})
NAMED_TUPLE_BASES = frozenset({"NamedTuple", "typing.NamedTuple"})
GENERATOR_EXPRESSIONS = (ast.Yield, ast.YieldFrom, ast.Await)
BUILTIN_SEQUENCES = {"tuple": ast.Tuple, "list": ast.List, "set": ast.Set}
# A name or call can lead to another, as in `def f(): x = f(); return x`.
MAX_DEPTH = 5
# A slice bound that astroid can't infer.
UNKNOWN = object()
# A slice bound that is some int from a parameter, enough to slice an empty sequence.
ANY_INT = object()


@on(ast.Assign)
def unbalanced_tuple_unpacking(node, module):
    target = node.targets[0]
    if not isinstance(target, (ast.Tuple, ast.List)) or any(isinstance(item, ast.Starred) for item in target.elts):
        return
    if not isinstance(node.value, (*SEQUENCES, ast.Name, ast.Attribute, ast.Call, ast.Subscript)):
        return
    inferred = infer_sequence(node.value, module)
    if inferred is None or _inside_abstract_class(node):
        return
    sequence, count = inferred
    if len(target.elts) != count:
        labels = len(target.elts)
        details = _details(sequence, node)
        yield "unbalanced-tuple-unpacking", node, (
            details, labels, "" if labels == 1 else "s", count, "" if count == 1 else "s")


def infer_sequence(expression, module, depth=0):
    """The node that astroid infers an expression to and its number of items, for the cases the file decides.

    Those are a tuple, list or set literal, the builtins tuple, list and set called on one, a name with one plain
    assignment of one, `self.name` with one assignment of one in the class, a call to a function or method in
    the file with one `return` of one, and `self` in a method of a NamedTuple class.
    """
    if depth > MAX_DEPTH:
        return None
    if isinstance(expression, SEQUENCES):
        if any(isinstance(item, ast.Starred) for item in expression.elts):
            return None
        return expression, len(expression.elts)
    if isinstance(expression, ast.Name):
        if _is_named_tuple_self(expression, module):
            cls = scope_of(expression).parent
            return cls, _named_tuple_field_count(cls)
        return infer_sequence(_single_assigned_value(expression, module), module, depth + 1)
    if isinstance(expression, ast.Attribute):
        if _is_guarded(expression):
            return None
        return infer_sequence(_instance_attribute_value(expression, module), module, depth + 1)
    if isinstance(expression, ast.Subscript) and isinstance(expression.slice, ast.Slice):
        return _sliced_sequence(expression, module, depth)
    if isinstance(expression, ast.Call):
        if is_builtin_call(expression, module, *BUILTIN_SEQUENCES):
            return _builtin_sequence(expression, module, depth)
        called = _called_definition(expression, module)
        if isinstance(called, ast.FunctionDef):
            return infer_sequence(_single_return_value(called), module, depth + 1)
    return None


def _details(sequence, node):
    if sequence.lineno is None:
        return ""
    return f"'{source(sequence)}'" if sequence.lineno == node.lineno else f"defined at line {sequence.lineno}"


def _sliced_sequence(subscript, module, depth):
    """astroid slices a list or tuple with the first value it infers for each bound, into a sequence with no line."""
    inferred = infer_sequence(subscript.value, module, depth + 1)
    if inferred is None or not isinstance(inferred[0], (ast.List, ast.Tuple)):
        return None
    elements = inferred[0].elts
    bounds = [_first_bound(bound, module, depth) for bound in
              (subscript.slice.lower, subscript.slice.upper, subscript.slice.step)]
    if UNKNOWN in bounds or bounds[2] == 0 or (elements and ANY_INT in bounds):
        return None
    sliced = elements[slice(*bounds)] if elements else []
    sequence = type(inferred[0])(elts=sliced, ctx=ast.Load())
    sequence.lineno = None
    return sequence, len(sliced)


def _first_bound(node, module, depth):
    """The first value astroid infers for a slice bound, if it is an int or None, else UNKNOWN or ANY_INT."""
    if node is None:
        return None
    if depth > MAX_DEPTH:
        return UNKNOWN
    depth += 1
    inferred = infer(node, module)
    if inferred is not None:
        is_bound = inferred.kind == "const" and (inferred.value is None or isinstance(inferred.value, int))
        return inferred.value if is_bound else UNKNOWN
    if isinstance(node, ast.Name):
        bindings = reaching_bindings(node, module)
        return _first_binding_bound(bindings[0], module, depth) if bindings else UNKNOWN
    if isinstance(node, ast.BinOp):
        return _combined_bound(node.op, _first_bound(node.left, module, depth),
                               _first_bound(node.right, module, depth))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return _combined_bound(ast.Sub(), 0, _first_bound(node.operand, module, depth))
    if isinstance(node, ast.Call):
        called = _called_definition(node, module)
        returned = _first_return(called) if isinstance(called, ast.FunctionDef) else UNKNOWN
        return returned if returned is UNKNOWN or returned is None else _first_bound(returned, module, depth)
    return UNKNOWN


def _first_binding_bound(binding, module, depth):
    if isinstance(binding, ast.arg):
        function = binding.parent.parent
        defaults = dict(zip(reversed([*function.args.posonlyargs, *function.args.args]),
                            reversed(function.args.defaults)))
        default = defaults.get(binding, UNKNOWN)
        return ANY_INT if default is not UNKNOWN and _first_bound(default, module, depth) is not UNKNOWN else UNKNOWN
    statement = binding.parent if isinstance(binding, ast.Name) else None
    if isinstance(statement, ast.AugAssign):
        earlier = reaching_bindings(binding, module)
        start = _first_binding_bound(earlier[0], module, depth) if earlier else UNKNOWN
        return _combined_bound(statement.op, start, _first_bound(statement.value, module, depth))
    if isinstance(statement, ast.Tuple) and isinstance(statement.parent, ast.Assign):
        return _first_unpacked_bound(binding, statement, module, depth)
    value = _assigned_value(binding) if isinstance(binding, ast.Name) else None
    return _first_bound(value, module, depth) if value is not None else UNKNOWN


def _first_unpacked_bound(binding, target, module, depth):
    """For `a, b = call()`, astroid's first value of `a` is the first item of the first tuple the call returns."""
    value = target.parent.value
    called = _called_definition(value, module) if isinstance(value, ast.Call) else None
    returned = _first_return(called) if isinstance(called, ast.FunctionDef) else UNKNOWN
    if not isinstance(returned, ast.Tuple) or len(returned.elts) != len(target.elts) or any(
            isinstance(item, ast.Starred) for item in (*returned.elts, *target.elts)):
        return UNKNOWN
    index = next(i for i, item in enumerate(target.elts) if item is binding)
    return _first_bound(returned.elts[index], module, depth)


def _combined_bound(operator, left, right):
    if UNKNOWN in (left, right) or None in (left, right):
        return UNKNOWN
    if ANY_INT in (left, right):
        return ANY_INT
    function = BINARY.get(type(operator))
    try:
        result = function(left, right)
    except Exception:
        return UNKNOWN
    return result if isinstance(result, int) else UNKNOWN


def _first_return(function):
    """The value of the first `return` in the function, None for a bare one, or UNKNOWN for a generator."""
    returns = []
    for node in walk_scope(function):
        if isinstance(node, GENERATOR_EXPRESSIONS):
            return UNKNOWN
        if isinstance(node, ast.Return):
            returns.append(node)
    if not returns:
        return None
    first = min(returns, key=lambda node: (node.lineno, node.col_offset))
    return first.value


def _builtin_sequence(call, module, depth):
    """astroid builds the tuple, list or set that tuple(), list() or set() returns when it knows the argument."""
    if call.keywords or len(call.args) > 1:
        return None
    items = []
    if call.args:
        argument = call.args[0]
        text = _string_value(argument, module)
        if text is not None:
            items = [ast.Constant(character) for character in text]
        elif isinstance(argument, ast.Dict) and None not in argument.keys:
            items = argument.keys
        else:
            inferred = infer_sequence(argument, module, depth + 1)
            if inferred is None or not isinstance(inferred[0], SEQUENCES):
                return None
            if type(inferred[0]) is BUILTIN_SEQUENCES[call.func.id]:
                return inferred
            items = inferred[0].elts
    kind = BUILTIN_SEQUENCES[call.func.id]
    if kind is ast.Set:
        if not all(isinstance(item, ast.Constant) for item in items):
            return None
        unique = {}
        for item in items:
            unique.setdefault(item.value, item)
        items = list(unique.values())
    sequence = ast.Set(elts=list(items)) if kind is ast.Set else kind(elts=list(items), ctx=ast.Load())
    sequence.lineno = call.lineno
    return sequence, len(items)


def _string_value(node, module):
    """The text of a string constant, or of a call to str(), which astroid takes as '' when it can't infer it."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if not is_builtin_call(node, module, "str") or node.keywords:
        return None
    inferred = infer(node, module)
    return inferred.value if inferred is not None and isinstance(inferred.value, str) else ""


def _single_assigned_value(name, module):
    """The value of the one plain assignment to a name that the name can see, or None."""
    if any(name.id in statement.names for statement in module.of_type(ast.Global, ast.Nonlocal)):
        return None
    binding = _single_binding(name, module)
    return _assigned_value(binding) if binding is not None else None


def _assigned_value(target):
    """The value of a plain assignment that the target is one of the targets of, or None."""
    statement = target.parent
    if isinstance(statement, ast.Assign) and any(item is target for item in statement.targets):
        return statement.value
    if isinstance(statement, ast.AnnAssign) and statement.target is target:
        return statement.value
    return None


def _single_binding(name, module):
    """The node that binds a name, if exactly one statement in the nearest scope that binds it does so.

    In the name's own scope, astroid only sees a binding that comes before the name.
    """
    found = scope_bindings(name.id, name, module)
    if len(found) != 1 or (not binding_scope(name, module)[1] and found[0].lineno > name.lineno):
        return None
    return found[0]


def _called_definition(call, module):
    """The node that defines what a call calls, for a call of a name or of a method on self, or None."""
    function = call.func
    if isinstance(function, ast.Name):
        return _single_binding(function, module)
    if isinstance(function, ast.Attribute) and isinstance(function.value, ast.Name):
        method = scope_of(call)
        if _is_instance_argument(function.value, method, module):
            return _class_method(method.parent, function.attr, module)
    return None


def _is_instance_argument(name, method, module):
    """True if a name is the first argument of the method it is in, and the method isn't static."""
    if not is_method(method) or _decorated_with(method, "staticmethod"):
        return False
    arguments = [*method.args.posonlyargs, *method.args.args]
    return bool(arguments) and arguments[0].arg == name.id and _single_binding(name, module) is arguments[0]


def _class_method(cls, name, module):
    bindings = local_bindings(cls, module).get(name, [])
    if len(bindings) != 1 or not isinstance(bindings[0], ast.FunctionDef):
        return None
    for node in ast.walk(cls):
        if isinstance(node, ast.Attribute) and node.attr == name and not isinstance(node.ctx, ast.Load):
            return None
    return bindings[0]


def _instance_attribute_value(attribute, module):
    """The value of `self.name` if the class assigns it once, in one of its methods, and not in its body."""
    method = scope_of(attribute)
    if not (isinstance(attribute.value, ast.Name) and _is_instance_argument(attribute.value, method, module)
            and not _decorated_with(method, "classmethod")):
        return None
    cls = method.parent
    if attribute.attr in local_bindings(cls, module):
        return None
    values = []
    for node in ast.walk(cls):
        if (isinstance(node, ast.Attribute) and node.attr == attribute.attr and not isinstance(node.ctx, ast.Load)
                and isinstance(node.value, ast.Name) and _is_instance_argument(node.value, scope_of(node), module)):
            values.append(_assigned_value(node))
    return values[0] if len(values) == 1 else None


def _single_return_value(function):
    returns = []
    for node in walk_scope(function):
        if isinstance(node, GENERATOR_EXPRESSIONS):
            return None
        if isinstance(node, ast.Return):
            returns.append(node)
    return returns[0].value if len(returns) == 1 else None


def _is_named_tuple_self(name, module):
    method = scope_of(name)
    return (is_method(method) and _is_named_tuple(method.parent) and _is_instance_argument(name, method, module)
            and not _decorated_with(method, "classmethod"))


def _decorated_with(function, name):
    return any(dotted_name(decorator) == name for decorator in function.decorator_list)


def _is_named_tuple(cls):
    return any(dotted_name(base) in NAMED_TUPLE_BASES for base in cls.bases)


def _named_tuple_field_count(cls):
    """astroid counts the names assigned in the class body, leaving out methods, classes and imports."""
    assigned, defined = set(), set()
    for node in walk_scope(cls):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            assigned.add(node.id)
        elif isinstance(node, (*FUNCTIONS, ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            defined.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
    return len(assigned - defined)


def _is_guarded(attribute):
    """True if a test that astroid takes as a constraint on the attribute guards the read, and may rule out its value."""
    current = attribute
    while current is not None and not isinstance(current, (*FUNCTIONS, ast.Lambda, ast.ClassDef, ast.Module)):
        parent = current.parent
        if isinstance(current, ast.stmt) and any(
                isinstance(sibling, (ast.If, ast.Assert)) and _constrains(sibling.test, attribute)
                for sibling in _earlier_siblings(current)):
            return True
        if isinstance(parent, (ast.If, ast.IfExp)) and current is not parent.test and _constrains(parent.test, attribute):
            return True
        if isinstance(parent, ast.BoolOp):
            earlier = parent.values[:next(i for i, value in enumerate(parent.values) if value is current)]
            if any(_constrains(value, attribute) for value in earlier):
                return True
        current = parent
    return False


def _earlier_siblings(statement):
    block = block_of(statement) or ()
    return block[:next((i for i, item in enumerate(block) if item is statement), 0)]


def _constrains(test, attribute):
    """True if the test matches one of astroid's constraint patterns for the attribute."""
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        return _constrains(test.operand, attribute)
    if isinstance(test, ast.BoolOp):
        return all(_constrains(value, attribute) for value in test.values)
    if isinstance(test, ast.Call) and isinstance(test.func, ast.Name) and test.func.id in ("isinstance", "callable"):
        return bool(test.args) and _same_attribute(test.args[0], attribute)
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        right = test.comparators[0]
        if isinstance(test.ops[0], (ast.Is, ast.IsNot)):
            return _same_attribute(test.left, attribute) and isinstance(right, ast.Constant) and right.value is None
        if isinstance(test.ops[0], (ast.Eq, ast.NotEq)):
            return _same_attribute(test.left, attribute) or _same_attribute(right, attribute)
        return False
    return _same_attribute(test, attribute)


def _same_attribute(node, attribute):
    return (isinstance(node, ast.Attribute) and node.attr == attribute.attr and isinstance(node.value, ast.Name)
            and isinstance(attribute.value, ast.Name) and node.value.id == attribute.value.id)


def _inside_abstract_class(node):
    cls = node.parent
    while cls is not None:
        if isinstance(cls, ast.ClassDef) and _is_abstract(cls):
            return True
        cls = cls.parent
    return False


def _is_abstract(cls):
    name = cls.name.lower()
    if name.endswith("mixin") or name.startswith("abstract") or name.startswith("base") or name.endswith("base"):
        return True
    if any(keyword.arg == "metaclass" and dotted_name(keyword.value) in ABSTRACT_METACLASSES
           for keyword in cls.keywords):
        return True
    for base in cls.bases:
        if isinstance(base, ast.Subscript):
            base = base.value
        if dotted_name(base) in ABSTRACT_BASES:
            return True
    return False
