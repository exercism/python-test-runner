# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/base/comparison_checker.py, pylint/extensions/comparison_placement.py
# and pylint/checkers/bad_chained_comparison.py. See NOTICE.

"""Comparisons that are redundant, misplaced or likely mistakes."""
import ast

from ..astutils import FUNCTIONS
from ..names import name_values, refers_to_builtin
from ..registry import on
from ..values.inference import infer

OPERATORS = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=",
             ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in"}
COMPARISON_OPERATORS = frozenset(("==", "!=", "<", ">", "<=", ">="))
TYPECHECK_OPERATORS = frozenset(("is", "is not", "==", "!="))
SEMANTIC_GROUPS = (COMPARISON_OPERATORS, frozenset(("is", "is not")), frozenset(("in", "not in")))
REVERSED = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
SINGLETONS = (True, False, None)
LITERAL_VALUES = (bytes, str, int, float)
LITERAL_NODES = (ast.List, ast.Dict, ast.Set)
TEST_PARENTS = (ast.While, ast.If, ast.IfExp, ast.Assert)


def operator(node, index=0):
    return OPERATORS[type(node.ops[index])]


@on(ast.Compare)
def bad_chained_comparison(node, module):
    operators = sorted({OPERATORS[type(op)] for op in node.ops})
    group = next(group for group in SEMANTIC_GROUPS if operators[0] in group)
    if not all(op in group for op in operators):
        incompatibles = ", ".join(f"'{op}'" for op in operators[:-1]) + f" and '{operators[-1]}'"
        yield "bad-chained-comparison", node, (str(len(node.ops)), incompatibles)


@on(ast.Compare)
def comparison_with_itself(node, module):
    left, right = node.left, node.comparators[0]
    if isinstance(left, ast.Constant) and isinstance(right, ast.Constant):
        left, right = left.value, right.value
    elif isinstance(left, ast.Name) and isinstance(right, ast.Name):
        left, right = left.id, right.id
    elif isinstance(left, ast.Attribute) and isinstance(right, ast.Attribute) and same_attribute_chain(left, right):
        left, right = ast.unparse(left), ast.unparse(right)
    else:
        return
    if left == right:
        yield "comparison-with-itself", node, (f"{left} {operator(node)} {right}",)


@on(ast.Compare)
def comparison_with_callable(node, module):
    if operator(node) not in COMPARISON_OPERATORS:
        return
    bare = sum(1 for operand in (node.left, node.comparators[0]) if is_bare_callable(operand, module))
    if bare == 1:
        yield "comparison-with-callable", node, None


@on(ast.Compare)
def unidiomatic_typecheck(node, module):
    if operator(node) not in TYPECHECK_OPERATORS:
        return
    left, right = node.left, node.comparators[0]
    if is_one_argument_call(left):
        found = is_type_x_is_y(left, right, module)
    elif isinstance(left, ast.Name) and is_one_argument_call(right):
        found = is_type_x_is_y(right, left, module)
    else:
        found = False
    if found:
        yield "unidiomatic-typecheck", node, None


@on(ast.Compare)
def singleton_comparison(node, module):
    if len(node.ops) != 1 or operator(node) not in ("==", "!="):
        return
    left, right = node.left, node.comparators[0]
    if is_singleton(left):
        singleton, other = left.value, right
    elif is_singleton(right):
        singleton, other = right.value, left
    else:
        return
    absence = operator(node) == "!="
    example = ("'{} is not {}'" if absence else "'{} is {}'").format(ast.unparse(left), ast.unparse(right))
    if singleton is None:
        suggestion = example
    else:
        truthiness = singleton is not absence
        template = "'bool({})'" if not is_test_condition(node) and truthiness else "'{}'"
        tested = template.format(("{}" if truthiness else "not {}").format(ast.unparse(other)))
        phrase = "truthiness" if truthiness else "falsiness"
        suggestion = f"{example} if checking for the singleton value {singleton}, or {tested} if testing for {phrase}"
    yield "singleton-comparison", node, (f"'{ast.unparse(node)}'", suggestion)


@on(ast.Compare)
def literal_comparison(node, module):
    if len(node.ops) != 1 or operator(node) not in ("is", "is not"):
        return
    literal = node.comparators[0]
    if isinstance(literal, ast.Constant):
        if literal.value is None or isinstance(literal.value, bool) or not isinstance(literal.value, LITERAL_VALUES):
            return
    elif not isinstance(literal, LITERAL_NODES):
        return
    incorrect = ast.unparse(node)
    equal, identity = ("!=", "is not") if "is not" in incorrect else ("==", "is")
    fixed = f"{ast.unparse(node.left)} {equal} {ast.unparse(literal)}"
    yield "literal-comparison", node, (incorrect, equal, identity, fixed)


@on(ast.Compare)
def misplaced_comparison_constant(node, module):
    if len(node.ops) != 1 or operator(node) not in COMPARISON_OPERATORS:
        return
    left, right = node.left, node.comparators[0]
    if isinstance(left, ast.Constant) and not isinstance(right, ast.Constant):
        reversed_operator = REVERSED.get(operator(node), operator(node))
        yield "misplaced-comparison-constant", node, (f"{ast.unparse(right)} {reversed_operator} {left.value!r}",)


def same_attribute_chain(left, right):
    while isinstance(left, ast.Attribute) and isinstance(right, ast.Attribute):
        if left.attr != right.attr:
            return False
        left, right = left.value, right.value
        if isinstance(left, ast.Name) and isinstance(right, ast.Name):
            return left.id == right.id
    return False


def is_bare_callable(node, module):
    """True for a function that doesn't raise, as Pylint counts callables for comparison-with-callable."""
    if not may_be_function(node, module):
        return False
    inferred = infer(node, module)
    if inferred is None or inferred.kind != "function":
        return False
    function = inferred.value
    if not isinstance(function, ast.AST):
        return True
    return not any(isinstance(statement, ast.Raise) for statement in function.body)


def may_be_function(node, module):
    """A quick test that rules out most operands before inference: a function is a name or an attribute."""
    if isinstance(node, ast.Attribute):
        return True
    if not isinstance(node, ast.Name):
        return False
    if refers_to_builtin(node, module):
        return True
    values = name_values(node, module)
    return bool(values) and any(isinstance(value, (*FUNCTIONS, ast.Name, ast.Attribute)) for value in values)


def is_one_argument_call(node):
    return isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords


def is_type_x_is_y(left, right, module):
    """True for `type(x) == Y`, except when Y is `type(...)` of something other than a literal."""
    if not is_type(left.func, module):
        return False
    if is_one_argument_call(right) and is_type(right.func, module):
        argument = infer(right.args[0], module)
        return argument is not None and (argument.kind == "const" or isinstance(argument.value, LITERAL_NODES))
    return True


def is_type(node, module):
    inferred = infer(node, module)
    return inferred is not None and inferred.kind == "class" and inferred.value is type


def is_singleton(node):
    return isinstance(node, ast.Constant) and any(node.value is value for value in SINGLETONS)


def is_test_condition(node):
    parent = node.parent
    if isinstance(parent, TEST_PARENTS):
        return parent.test is node or any(child is node for child in ast.walk(parent.test))
    if isinstance(parent, ast.comprehension):
        return any(condition is node for condition in parent.ifs)
    return (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and parent.func.id == "bool"
            and any(child is node for child in ast.walk(parent)))
