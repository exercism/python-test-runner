"""Read authored test bodies from collected callables, independently of node IDs."""
import ast
import inspect
from io import StringIO
from textwrap import dedent, indent
import tokenize

from .data import SourceRange


class SourceExtractor:
    """Cache callable source for one run, without interpreting pytest identities."""

    def __init__(self):
        self._cache = {}

    def function_source(self, function):
        """Return an inspect-able Python function's body, or empty source if unavailable."""
        try:
            function = inspect.unwrap(function)
            function = getattr(function, "__func__", function)
            if not inspect.isfunction(function):
                return ""
            if function in self._cache:
                return self._cache[function]
            lines, _ = inspect.getsourcelines(function)
            source = "".join(lines)

            # A method may contain unindented multiline-string contents.
            # Indent a parsing-only copy; retain the authored text for output.
            block = ast.parse("if True:\n" + indent(source, "    ")).body[0]
            definition = next(
                node for node in block.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            )
            span = SourceRange(definition.lineno - 1, definition.end_lineno - 1)
            body = self._body(source, span)

        except (OSError, TypeError, ValueError, SyntaxError, StopIteration, tokenize.TokenError):
            return ""
        self._cache[function] = body
        return body

    @staticmethod
    def _body(source, span):
        """Find the signature's closing colon without dropping initial body comments."""
        depth = 0
        for token in tokenize.generate_tokens(StringIO(source).readline):
            if token.start[0] < span.lineno:
                continue
            if token.type != tokenize.OP:
                continue
            if token.string in "([{":
                depth += 1
            elif token.string in ")]}":
                depth -= 1
            elif token.string == ":" and depth == 0:
                row, column = token.end
                lines = source.splitlines(keepends=True)
                tail = lines[row - 1][column:]
                rest = "".join(lines[row:span.end_lineno])
                if tail.strip() and not tail.lstrip().startswith("#"):
                    rest = tail + rest
                return dedent(rest).rstrip("\r\n")
        return ""
