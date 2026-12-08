# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Functions with too many nested blocks."""
import ast

from ..astutils import FUNCTIONS, is_elif, scope_of
from ..config import MAX_NESTED_BLOCKS
from ..registry import on

# Pylint counts only these. A `with`, `async for` or `match` block resets the count of the blocks inside it.
BLOCKS = (ast.If, ast.Try, ast.While, ast.For)
STATEMENT_LISTS = ("body", "handlers", "orelse", "finalbody", "cases")


@on(ast.Module)
def too_many_nested_blocks(node, module):
    """Follow Pylint's walk through the file, which keeps one stack of open blocks for the whole file."""
    walker = NestedBlocks(module)
    walker.visit_children(node)
    return walker.findings


class NestedBlocks:
    def __init__(self, module):
        self.module = module
        self.stack = []
        self.findings = []

    def visit_children(self, node):
        for field in STATEMENT_LISTS:
            for child in getattr(node, field, ()):
                self.visit(child)

    def visit(self, node):
        if isinstance(node, BLOCKS):
            self.enter_block(node)
        self.visit_children(node)
        if isinstance(node, ast.FunctionDef):
            self.report(self.stack)
            self.stack = []

    def enter_block(self, node):
        scope = scope_of(node)
        if not isinstance(scope, FUNCTIONS):
            return
        previous = self.stack[:]
        if node.parent is scope:
            self.stack = [node]
        else:
            while self.stack and self.stack[-1] is not node.parent:
                self.stack.pop()
            if self.stack and is_elif(node, self.module):
                self.stack.pop()
            self.stack.append(node)
        if len(previous) > len(self.stack):
            self.report(previous)

    def report(self, blocks):
        if len(blocks) > MAX_NESTED_BLOCKS:
            self.findings.append(("too-many-nested-blocks", blocks[0], (len(blocks), MAX_NESTED_BLOCKS)))
