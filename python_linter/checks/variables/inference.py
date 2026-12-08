# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/utils.py. See NOTICE.

"""The inference the variables checks need, decided from the file alone. Anything else is unknown."""
import ast
import functools
import itertools
import operator

from ...astutils import FUNCTIONS, in_lambda_body
from ...classes.members import instance_class
from ...lookup import lookup
from ...module import per_node
from ...names import refers_to_builtin
from ...scopes import body

# Stands for a value that can't be worked out from the file, the way astroid's Uninferable does.
UNKNOWN = object()
MAX_DEPTH = 5
TERMINATING_QNAMES = frozenset({"sys.exit", "os._exit", "posix._exit", "nt._exit"})
TERMINATING_BUILTINS = frozenset({"exit", "quit"})
NO_RETURN_QNAMES = frozenset({"typing.NoReturn", "typing_extensions.NoReturn", "typing.Never",
                              "typing_extensions.Never"})
TEST_CASES = frozenset({"unittest.TestCase", "unittest.case.TestCase"})
TYPE_CHECKING_QNAMES = frozenset({"typing.TYPE_CHECKING", "typing_extensions.TYPE_CHECKING"})
OVERLOADS = frozenset({"typing.overload", "typing_extensions.overload"})
UNARY = {ast.Not: operator.not_, ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Invert: operator.invert}
BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Mod: operator.mod,
          ast.FloorDiv: operator.floordiv, ast.Div: operator.truediv, ast.BitAnd: operator.and_,
          ast.BitOr: operator.or_}
MAX_COMBINATIONS = 64
NUMBERS = (int, float, bool, complex)
COMPARE = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le,
           ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Is: operator.is_, ast.IsNot: operator.is_not,
           ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b}
# Builtin functions that astroid has no inference for, so calling one makes inference fail.
UNINFERABLE_BUILTINS = frozenset({
    "abs", "aiter", "all", "anext", "any", "ascii", "bin", "breakpoint", "chr", "compile", "delattr", "dir", "divmod",
    "eval", "exec", "format", "globals", "hash", "hex", "id", "input", "iter", "locals", "max", "min", "next", "oct",
    "open", "ord", "pow", "print", "repr", "round", "setattr", "sorted", "sum", "vars"})
BUILTIN_CONTAINERS = frozenset({"list", "tuple", "set", "frozenset", "dict", "enumerate", "zip", "reversed", "map",
                                "filter"})
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
LOOP_TARGETS = (ast.For, ast.AsyncFor, ast.comprehension)


def binding_of(scopes, node):
    """The one binding a Name refers to, or None if there are none or several."""
    _, bindings = lookup(scopes, node, node.id)
    return bindings[0] if len(bindings) == 1 else None


def first_qualified_name(scopes, node, depth=0):
    """The dotted name an imported name or attribute chain stands for, such as 'sys.exit', or None.

    names.qualified_name needs every binding of the name to agree. This follows only the first binding the name
    can refer to, like astroid's first inferred value, and follows `name = other` assignments.
    """
    if isinstance(node, ast.Attribute):
        owner = first_qualified_name(scopes, node.value, depth)
        return f"{owner}.{node.attr}" if owner else None
    if not isinstance(node, ast.Name) or depth > MAX_DEPTH:
        return None
    _, bindings = lookup(scopes, node, node.id)
    binding = bindings[0] if bindings else None
    if isinstance(binding, ast.Import):
        for alias in binding.names:
            if alias.asname == node.id:
                return alias.name
            if not alias.asname and alias.name.split(".")[0] == node.id:
                return node.id
    if isinstance(binding, ast.ImportFrom) and not binding.level:
        for alias in binding.names:
            if (alias.asname or alias.name) == node.id or alias.name == "*":
                return f"{binding.module}.{alias.name if alias.name != '*' else node.id}"
    parent = scopes.parent(binding) if isinstance(binding, ast.Name) else None
    if isinstance(parent, ast.Assign) and isinstance(parent.value, (ast.Name, ast.Attribute)):
        return first_qualified_name(scopes, parent.value, depth + 1)
    return None


def infer_constants(scopes, node, depth=0):
    """The constant values a node can have, with UNKNOWN for any other value, like astroid's infer_all.

    An empty list means inference failed, such as for a name that is never bound.
    """
    if depth == 0:
        return _constants(node, scopes.module)
    return _infer_constants(scopes, node, depth)


@per_node
def _constants(node, module):
    return _infer_constants(module.scopes, node, 0)


def _infer_constants(scopes, node, depth):
    if depth > MAX_DEPTH:
        return [UNKNOWN]
    kind = type(node)
    if kind is ast.Constant:
        return [node.value]
    if kind is ast.Name:
        return _infer_name(scopes, node, depth)
    if kind is ast.Attribute:
        return [False] if first_qualified_name(scopes, node) in TYPE_CHECKING_QNAMES else [UNKNOWN]
    if kind is ast.NamedExpr:
        return infer_constants(scopes, node.value, depth + 1)
    if kind is ast.UnaryOp:
        return _combine(UNARY.get(type(node.op)), infer_constants(scopes, node.operand, depth + 1))
    if kind is ast.BinOp:
        left, right = infer_constants(scopes, node.left, depth + 1), infer_constants(scopes, node.right, depth + 1)
        if not all(type(value) in NUMBERS for value in (*left, *right)):
            return [UNKNOWN]
        return _combine(BINARY.get(type(node.op)), left, right)
    if kind is ast.BoolOp:
        operands = [infer_constants(scopes, value, depth + 1) for value in node.values]
        return _combine(_and if isinstance(node.op, ast.And) else _or, *operands)
    if kind is ast.Compare and len(node.ops) == 1:
        return _combine(COMPARE.get(type(node.ops[0])), _operand(scopes, node.left, depth + 1),
                        _operand(scopes, node.comparators[0], depth + 1))
    if kind is ast.Call:
        return _infer_call(scopes, node, depth)
    return [UNKNOWN]


def _operand(scopes, node, depth):
    """A comparison's operand. Literal containers count too, as astroid compares them by value."""
    if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        try:
            return [ast.literal_eval(node)]
        except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            return [UNKNOWN]
    return infer_constants(scopes, node, depth)


def _infer_call(scopes, call, depth):
    """What a call to a function of the file returns: its return values, or None if it has no `return`."""
    if _builtin_call_fails(scopes, call):
        return []
    function = called_function(scopes, call)
    if function is None or isinstance(function, ast.AsyncFunctionDef):
        return [UNKNOWN]
    if any(scopes.frame(node) is function for node in scopes.nodes_of_class(function, (ast.Yield, ast.YieldFrom))):
        return [UNKNOWN]
    returns = [node for node in scopes.nodes_of_class(function, ast.Return) if scopes.frame(node) is function]
    if not returns:
        statements = body(function)
        first = statements[0] if statements else None
        placeholder = all(isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is ...
                          for s in statements)
        return [UNKNOWN] if placeholder or isinstance(first, (ast.Pass, ast.Raise)) else [None]
    values = []
    for node in returns:
        values.extend((infer_constants(scopes, node.value, depth + 1) or [UNKNOWN]) if node.value is not None
                      else [None])
    return values


def _builtin_call_fails(scopes, call):
    """True for a call to a builtin function that astroid can't infer, such as `max(x)` or `len(parameter)`."""
    func = call.func
    if not isinstance(func, ast.Name) or not refers_to_builtin(func, scopes.module):
        return False
    if func.id in UNINFERABLE_BUILTINS:
        return True
    return (func.id == "len" and len(call.args) == 1 and not call.keywords
            and _plainly_uninferable(scopes, call.args[0], 0))


def _plainly_uninferable(scopes, node, depth):
    """True for a value that astroid can't infer, so that len() of it fails.

    Such values are parameters, loop variables over them, comprehensions, and items, attributes, method results
    and builtin calls built from them.
    """
    if depth > MAX_DEPTH:
        return False
    if isinstance(node, COMPREHENSIONS):
        return True
    if isinstance(node, (ast.Subscript, ast.Attribute)):
        return _plainly_uninferable(scopes, node.value, depth + 1)
    if isinstance(node, ast.Call):
        return _plainly_uninferable_call(scopes, node, depth)
    if not isinstance(node, ast.Name):
        return False
    _, bindings = lookup(scopes, node, node.id)
    return bool(bindings) and all(_plainly_uninferable_binding(scopes, binding, depth) for binding in bindings)


def _plainly_uninferable_call(scopes, call, depth):
    func = call.func
    if isinstance(func, ast.Attribute):
        return _plainly_uninferable(scopes, func.value, depth + 1)
    if not isinstance(func, ast.Name) or not refers_to_builtin(func, scopes.module):
        return False
    if func.id in UNINFERABLE_BUILTINS:
        return True
    return (func.id in BUILTIN_CONTAINERS and bool(call.args) and not call.keywords
            and all(_plainly_uninferable(scopes, argument, depth + 1) for argument in call.args))


def _plainly_uninferable_binding(scopes, binding, depth):
    if isinstance(binding, ast.arg):
        return _is_plain_parameter(scopes, binding)
    loop = scopes.first_ancestor(binding, LOOP_TARGETS) if isinstance(binding, ast.Name) else None
    return (loop is not None and _in_target(binding, loop.target)
            and _plainly_uninferable(scopes, loop.iter, depth + 1))


def _in_target(name, target):
    return any(node is name for node in ast.walk(target))


def _is_plain_parameter(scopes, binding):
    """True for a parameter that astroid can't infer: not *args, **kwargs or a method's first parameter."""
    arguments = binding.parent
    if binding is arguments.vararg or binding is arguments.kwarg:
        return False
    function = arguments.parent
    positional = [*arguments.posonlyargs, *arguments.args]
    in_class = isinstance(scopes.parent(function), ast.ClassDef)
    return not (in_class and isinstance(function, FUNCTIONS) and positional and positional[0] is binding)


def _infer_name(scopes, node, depth):
    _, bindings = lookup(scopes, node, node.id)
    values = []
    for binding in bindings:
        values.extend(_infer_binding(scopes, binding, depth))
    return values


def _infer_binding(scopes, binding, depth):
    if isinstance(binding, ast.ImportFrom):
        names = {alias.asname or alias.name: alias.name for alias in binding.names}
        if binding.module in ("typing", "typing_extensions") and names.get("TYPE_CHECKING") == "TYPE_CHECKING":
            return [False]
        return [UNKNOWN]
    parent = scopes.parent(binding) if isinstance(binding, ast.Name) else None
    if isinstance(parent, (ast.Assign, ast.AnnAssign)) and parent.value is not None:
        return infer_constants(scopes, parent.value, depth + 1) or [UNKNOWN]
    return [UNKNOWN]


def _and(*values):
    return functools.reduce(lambda first, second: first and second, values)


def _or(*values):
    return functools.reduce(lambda first, second: first or second, values)


def _combine(function, *operands):
    """Apply the function to every combination of the operands' possible values.

    If inference fails for any operand, it fails for the whole expression, as in astroid.
    """
    if not all(operands):
        return []
    if function is None or any(not values or UNKNOWN in values for values in operands):
        return [UNKNOWN]
    if functools.reduce(operator.mul, map(len, operands)) > MAX_COMBINATIONS:
        return [UNKNOWN]
    results = []
    for values in itertools.product(*operands):
        try:
            results.append(function(*values))
        except Exception:
            return [UNKNOWN]
    return results


def safe_constant(scopes, node):
    """The value safe_infer gives for a node, if it is a constant: (True, value), else (False, None)."""
    values = infer_constants(scopes, node)
    if not values or UNKNOWN in values or len({type(value) for value in values}) > 1:
        return False, None
    return True, values[0]


def is_terminating_call(scopes, call):
    """True for calls such as sys.exit(), exit(), or a call to a function of the file annotated NoReturn."""
    func = call.func
    if not isinstance(func, (ast.Name, ast.Attribute)) or in_lambda_body(call):
        return False
    if isinstance(func, ast.Name) and func.id in TERMINATING_BUILTINS and refers_to_builtin(func, scopes.module):
        return True
    if first_qualified_name(scopes, func) in TERMINATING_QNAMES:
        return True
    function = called_function(scopes, call)
    if function is None or (isinstance(function, ast.AsyncFunctionDef) and not isinstance(call.parent, ast.Await)):
        return isinstance(func, ast.Attribute) and func.attr == "fail" and _in_test_case(scopes, func)
    returns = function.returns
    return (isinstance(returns, (ast.Name, ast.Attribute)) and not is_overload_stub(scopes, function)
            and first_qualified_name(scopes, returns) in NO_RETURN_QNAMES)


def called_function(scopes, call):
    """The function of the file that a call calls by name, or as `self.method`."""
    func = call.func
    if isinstance(func, ast.Name):
        binding = binding_of(scopes, func)
        return binding if isinstance(binding, FUNCTIONS) else None
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        klass = instance_class(func.value, scopes.module)
        if klass is not None:
            return next((item for item in body(klass) if isinstance(item, FUNCTIONS) and item.name == func.attr),
                        None)
    return None


def _in_test_case(scopes, func):
    klass = instance_class(func.value, scopes.module) if isinstance(func.value, ast.Name) else None
    return klass is not None and any(first_qualified_name(scopes, base) in TEST_CASES for base in klass.bases)


def is_overload_stub(scopes, function):
    for decorator in function.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = first_qualified_name(scopes, target)
        if name in OVERLOADS or (isinstance(target, ast.Name) and target.id == "overload" and name is None
                                 and isinstance(binding_of(scopes, target), FUNCTIONS)):
            return True
    return False


def in_type_checking_block(scopes, node):
    """True if the node is guarded by `if TYPE_CHECKING:`."""
    for ancestor in scopes.ancestors(node):
        if not isinstance(ancestor, ast.If):
            continue
        test = ancestor.test
        if isinstance(test, ast.Name):
            if test.id != "TYPE_CHECKING":
                continue
            _, bindings = lookup(scopes, test, test.id)
            if not bindings:
                return False
            first = bindings[0]
            if isinstance(first, ast.ImportFrom) and first.module == "typing":
                return True
            if safe_constant(scopes, test) == (True, False):
                return True
        elif isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING":
            if isinstance(test.value, ast.Name) and first_qualified_name(scopes, test.value) == "typing":
                return True
    return False


def calls_locals_after(scopes, statement, scope):
    """True if the scope calls the builtin locals() after the statement's line."""
    if "locals" not in scopes.module.source:
        return False
    skip = (*FUNCTIONS, ast.ClassDef, ast.Import, ast.ImportFrom)
    for call in scopes.nodes_of_class(scope, ast.Call, skip):
        if (isinstance(call.func, ast.Name) and call.func.id == "locals" and refers_to_builtin(call.func, scopes.module)
                and statement.lineno < call.lineno):
            return True
    return False
