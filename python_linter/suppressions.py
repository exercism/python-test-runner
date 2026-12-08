# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""`# pylint: disable=...` comments, and which findings they switch off."""
import ast
import re
import tokenize

from .messages import MESSAGES
from .pylint_names import NAMES, OLD_NAMES


PRAGMA = re.compile(r"""
    (?:^\s*\#.*|\s*|\s*\#.*(?=\#.*?\bpylint:))
    (\#.*?\bpylint:\s*([^;#\n]+))
    [;#]{0,1}
""", re.VERBOSE)
ATOMIC_KEYWORDS = frozenset({"disable-all", "skip-file"})
MESSAGE_KEYWORDS = frozenset({"disable-next", "disable-msg", "enable-msg", "disable", "enable"})
PRAGMA_TOKEN = re.compile(
    r"(?P<KEYWORD>\b(%s)\b)|(?P<MESSAGE_STRING>[0-9A-Za-z\-\_]{2,})|(?P<ASSIGN>=)|(?P<MESSAGE_NUMBER>[CREIWF]{1}\d*)"
    % "|".join(sorted(ATOMIC_KEYWORDS | MESSAGE_KEYWORDS, key=len, reverse=True)))
MESSAGE_ID = re.compile(r"[a-zA-Z]\d{4}")
CATEGORIES = frozenset("IRCWEF")
BLOCK_FIELDS = ("body", "orelse", "finalbody")
END_OF_FILE = 10**9


class Suppressions:
    def __init__(self, module):
        self.skip_file = False
        self.unknown_options = []
        self._ranges = []
        if "pylint:" in module.source:
            self._read(module)

    def suppresses(self, finding):
        return self.disables(finding.symbol, finding.line)

    def disables(self, symbol, line):
        """True if a comment switches the message off on that line."""
        id = MESSAGES[symbol][0]
        enabled = True
        for first, last, names, enables in self._ranges:
            if first <= line <= last and names & {symbol, id, id[0], "all"}:
                enabled = enables
        return not enabled

    def _read(self, module):
        for token in module.tokens:
            if token.type != tokenize.COMMENT:
                continue
            match = PRAGMA.search(token.string)
            if not match:
                continue
            line = token.start[0]
            for action, names in pragmas(match.group(2)):
                if action in ATOMIC_KEYWORDS:
                    self.skip_file = True
                    return
                action = action.removesuffix("-msg")
                names = [normalised(name) for name in names]
                if action == "disable" and "all" in names:
                    self.skip_file = True
                    return
                if action == "disable-next":
                    lines = (line + 1, line + 1)
                else:
                    first, last = covered_lines(module.tree, line)
                    lines = (line if action == "enable" else first, last)
                for name in names:
                    self._apply(name, action, line, lines)

    def _apply(self, name, action, line, lines):
        """Pylint handles the names in a comment one at a time, so a name can switch off the report of a later one."""
        if name not in NAMES and name not in CATEGORIES and name != "all":
            if not self.disables("unknown-option-value", line):
                self.unknown_options.append((line, action, name))
            return
        names = frozenset({name, *OLD_NAMES.get(name, ())})
        self._ranges.append((*lines, names, action == "enable"))


def pragmas(text):
    """Each action in a pragma's text, with the names it lists, as Pylint's parse_pragma reads them.

    Pylint skips any text that isn't a keyword, a name or `=`, so the words of a reason after the names count as
    names. If the text breaks Pylint's grammar, Pylint drops the action it was reading and the rest of the text.
    """
    action, names, needs_assign = None, [], False
    for match in PRAGMA_TOKEN.finditer(text):
        kind, value = match.lastgroup, match.group()
        if kind == "ASSIGN":
            if not needs_assign:
                return
            needs_assign = False
        elif needs_assign:
            return
        elif kind == "KEYWORD":
            if action:
                if not names and action in MESSAGE_KEYWORDS:
                    return
                yield action, names
            action, names, needs_assign = value, [], value in MESSAGE_KEYWORDS
        else:
            names.append(value)
    if action and (names or action in ATOMIC_KEYWORDS):
        yield action, names


def normalised(name):
    name = name.strip()
    return name.upper() if MESSAGE_ID.fullmatch(name) else name


def covered_lines(tree, line):
    """The first and last line that a comment on `line` applies to.

    Pylint gives the comment to the smallest node that has the line inside it.
    A comment inside a statement applies up to the end of that statement.
    A comment on its own line in a block applies up to the end of that block.
    """
    node = innermost(tree, line)
    if isinstance(node, ast.Module):
        statements = [child for child in node.body if not _is_docstring(node, child)]
        return (1 if statements and line <= statements[0].lineno else line), END_OF_FILE
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return _lines_in_definition(node, line)
    for field in BLOCK_FIELDS:
        block = getattr(node, field, None)
        if isinstance(block, list) and block and isinstance(block[0], ast.stmt):
            if _starts_block(node, field, block, line):
                if field == "finalbody" and line < block[0].lineno:
                    return line, block[0].end_lineno
                return line, block[-1].end_lineno
    return line, node.end_lineno


def innermost(node, line):
    for child in ast.iter_child_nodes(node):
        if _is_docstring(node, child):
            continue
        if getattr(child, "lineno", None) is not None and _first_line(child) <= line <= child.end_lineno:
            return innermost(child, line)
    return node


def _first_line(node):
    decorators = getattr(node, "decorator_list", None)
    return decorators[0].lineno if decorators else node.lineno


def _lines_in_definition(node, line):
    statements = [child for child in node.body if not _is_docstring(node, child)]
    first = statements[0].lineno if statements else node.end_lineno
    if isinstance(node, ast.ClassDef):
        return (node.lineno if line <= first else line), node.end_lineno
    if line <= _signature_end(node):
        return line, line
    return (node.lineno if line <= first else line), node.end_lineno


def _signature_end(function):
    parts = [*ast.iter_child_nodes(function.args), function.returns]
    return max([function.lineno, *(part.end_lineno for part in parts if part is not None)])


def _starts_block(node, field, block, line):
    """True if `line` is in this block, or on the line that opens it."""
    if block[0].lineno <= line <= block[-1].end_lineno:
        return True
    if field == "body":
        opens_body = isinstance(node, (ast.Try, ast.TryStar)) and line == node.lineno
        return opens_body or node.lineno < line < block[0].lineno
    return _end_of_earlier_blocks(node, field) < line < block[0].lineno


def _end_of_earlier_blocks(node, field):
    handlers = getattr(node, "handlers", None)
    earlier = handlers[-1].body if handlers else node.body
    if field == "finalbody" and node.orelse:
        earlier = node.orelse
    return earlier[-1].end_lineno


def _is_docstring(parent, child):
    return (isinstance(parent, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and parent.body and parent.body[0] is child
            and isinstance(child, ast.Expr) and isinstance(child.value, ast.Constant)
            and isinstance(child.value.value, str))
