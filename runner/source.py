"""Extract test bodies independently of pytest collection ordering."""
from ast import AsyncFunctionDef, ClassDef, FunctionDef, NodeVisitor, parse
from pathlib import Path
from typing import Dict, overload

from .data import Hierarchy, SourceRange


# pylint: disable=invalid-name, no-self-use


class SourceExtractor(NodeVisitor):
    """Cache source boundaries and extract the bodies of test definitions."""

    _cache: Dict[Hierarchy, SourceRange] = {}

    def __init__(self, root: Hierarchy) -> None:
        super().__init__()
        self._hierarchy = [root]

    def visit_ClassDef(self, node: ClassDef) -> None:
        """
        Handles class definitions.
        """
        # Source keys follow lexical class names, not their runtime inheritance.
        self._hierarchy.append(Hierarchy(node.name))
        try:
            self.generic_visit(node)
        finally:
            self._hierarchy.pop()

    @overload
    def _visit_definition(self, node: FunctionDef) -> None:
        ...

    @overload
    def _visit_definition(self, node: AsyncFunctionDef) -> None:
        ...

    def _visit_definition(self, node):
        if node.name.startswith("test_"):
            testinfo = SourceRange(node.lineno, node.end_lineno)
            self._cache[self.get_hierarchy(Hierarchy(node.name))] = testinfo

        self.generic_visit(node)

    def visit_FunctionDef(self, node: FunctionDef) -> None:
        """
        Handles test definitions
        """
        self._visit_definition(node)

    def visit_AsyncFunctionDef(self, node: AsyncFunctionDef) -> None:
        """
        Handles async test definitions
        """
        self._visit_definition(node)

    def get_hierarchy(self, name: Hierarchy) -> Hierarchy:
        """
        Returns the hierarchy :: joined.
        """
        return Hierarchy("::".join(self._hierarchy + [name]))


    @classmethod
    def function_source(cls, test_id: Hierarchy, source: Path) -> str:
        """

        :param test_id: Hierarchy position of test in AST
        :param source: Path of source code file
        :return: str of the source code of the given test.
        """
        text = source.read_text()
        if test_id not in cls._cache:
            tree = parse(text, source.name)
            cls(Hierarchy(test_id.split("::")[0])).visit(tree)

        testinfo = cls._cache[test_id]
        lines = text.splitlines()[testinfo.lineno: testinfo.end_lineno]

        if not lines[-1]:
            lines.pop()

        # Dedents source.
        while all(line.startswith(' ') for line in lines if line):
            lines = [line[1:] if line else line for line in lines]
        return '\n'.join(lines)
