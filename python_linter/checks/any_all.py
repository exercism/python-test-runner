# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/extensions/for_any_all.py. See NOTICE.

"""`for` loops that only test a condition and could be any() or all()."""
import ast

from ..astutils import next_sibling, previous_sibling
from ..registry import on


@on(ast.For)
def consider_using_any_or_all(node, module):
    if len(node.body) != 1 or not isinstance(node.body[0], ast.If):
        return
    test = node.body[0]
    children = [test.test, *test.body, *test.orelse]
    if any(isinstance(child, ast.If) for child in children):
        return
    after = next_sibling(node)
    if assigns_then_returns_flag(node, children, after):
        yield "consider-using-any-or-all", node, suggestion(node, after.value.id)
    elif len(children) == 2 and returns_bool(children[1]) and returns_bool(after):
        yield "consider-using-any-or-all", node, suggestion(node, after.value.value)


def assigns_then_returns_flag(node, children, after):
    """True for a flag set to a bool before the loop, set again in the `if`, and returned after the loop."""
    before = previous_sibling(node)
    if not assigns_bool(before):
        return False
    assignments = [child for child in children if isinstance(child, ast.Assign)]
    if not assignments:
        return False
    flag = before.targets[0]
    target = assignments[0].targets[0]
    return (isinstance(flag, ast.Name) and isinstance(target, ast.Name) and target.id == flag.id
            and isinstance(after, ast.Return) and isinstance(after.value, ast.Name) and after.value.id == flag.id)


def assigns_bool(node):
    return isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, bool)


def returns_bool(node):
    return isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, bool)


def suggestion(node, final_return):
    """The any() or all() call to suggest. `final_return` is what the function returns if no item passes the test."""
    test = node.body[0].test
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        test = test.operand
        function = "all" if final_return else "not all"
    else:
        function = "not any" if final_return else "any"
    return f"{function}({ast.unparse(test)} for {ast.unparse(node.target)} in {ast.unparse(node.iter)})"
