# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/format.py and pylint/checkers/refactoring/refactoring_checker.py.
# See NOTICE.

"""Layout: indentation, semicolons, parentheses after keywords, trailing lines and commas, statements per line."""
import ast
import tokenize

from ..astutils import docstring_node
from ..config import INDENT_STRING, SINGLE_LINE_CLASS_STMT, SINGLE_LINE_IF_STMT
from ..registry import on

KEYWORD_TOKENS = frozenset({
    "assert", "del", "elif", "except", "for", "if", "in", "not", "raise", "return", "while", "yield", "with", "=", ":=",
})
CLOSING_TOKENS = frozenset({":", ")", "]", "}", "in"})
LINE_END_TOKENS = frozenset({tokenize.NEWLINE, tokenize.ENDMARKER, tokenize.COMMENT})
LITERAL_TOKENS = frozenset({tokenize.STRING, tokenize.NUMBER})
TRAILING_TOKENS = frozenset({tokenize.NEWLINE, tokenize.COMMENT})
INDENT_TYPE = "tabs" if INDENT_STRING[0] == "\t" else "spaces"
BLOCK_HOLDERS = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.If, ast.For, ast.AsyncFor,
                 ast.While, ast.With, ast.AsyncWith, ast.Try, ast.TryStar, ast.ExceptHandler, ast.match_case)
BLOCK_FIELDS = ("body", "handlers", "orelse", "finalbody")
DEFINITIONS = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


@on(ast.Module)
def token_layout(node, module):
    """Reports bad-indentation, unnecessary-semicolon, superfluous-parens, trailing-comma-tuple, trailing-newlines."""
    tokens = module.tokens
    indents = [0]
    check_equal = False
    line_num = 0
    last_blank_line = 0
    line_start = 0
    for index, (kind, string, start, _, line) in enumerate(tokens):
        if start[0] != line_num:
            line_num = start[0]
            if ends_with_semicolon(tokens, index - 1):
                yield "unnecessary-semicolon", tokens[index - 1].start[0], None
        if kind == tokenize.NEWLINE:
            check_equal = True
            line_start = index + 1
        elif kind == tokenize.INDENT:
            check_equal = False
            yield from indentation(string, indents[-1] + 1, line_num)
            indents.append(indents[-1] + 1)
        elif kind == tokenize.DEDENT:
            check_equal = True
            if len(indents) > 1:
                del indents[-1]
        elif kind == tokenize.NL:
            if not line.strip("\r\n"):
                last_blank_line = line_num
        elif kind != tokenize.COMMENT and check_equal:
            check_equal = False
            yield from indentation(line, indents[-1], line_num)

        if string in KEYWORD_TOKENS:
            yield from keyword_parentheses(tokens, index)
        elif string == "," and kind == tokenize.OP and is_trailing_comma(tokens, index, line_start):
            yield "trailing-comma-tuple", start[0], None

    line_num -= 1
    if line_num == last_blank_line and line_num > 0:
        yield "trailing-newlines", line_num, None


def ends_with_semicolon(tokens, line_end):
    """True if the line that ends at this token ends with a semicolon, perhaps followed by a comment."""
    if line_end > 0 and tokens[line_end - 1].string == ";" and tokens[line_end - 1].type == tokenize.OP:
        return True
    return (line_end > 1 and tokens[line_end - 2].string == ";" and tokens[line_end - 2].type == tokenize.OP
            and tokens[line_end - 1].type == tokenize.COMMENT)


def indentation(string, expected, line_num):
    level = 0
    unit_size = len(INDENT_STRING)
    while string[:unit_size] == INDENT_STRING:
        string = string[unit_size:]
        level += 1
    extra = len(string) - len(string.lstrip(" \t"))
    if level != expected or extra:
        yield "bad-indentation", line_num, (level * unit_size + extra, INDENT_TYPE, expected * unit_size)


def keyword_parentheses(tokens, start):
    """Unnecessary parentheses: exactly one balanced outer pair, without commas, after a keyword.

    For example `if (x):` and `return (y)`.
    """
    if start + 1 >= len(tokens) or tokens[start + 1].string != "(":
        return
    if tokens[start].string == "not" and start > 0 and tokens[start - 1].string == "is":
        return
    found_and_or = False
    contains_walrus = False
    walrus_depth = 0
    contains_double_parens = 0
    depth = 0
    keyword = tokens[start].string
    line_num = tokens[start].start[0]
    for i in range(start, len(tokens) - 1):
        token = tokens[i]
        following = tokens[i + 1]
        if token.type == tokenize.NL:
            return
        if token.string == ":=" or token.string + following.string == ":=":
            contains_walrus = True
            walrus_depth = depth
        if token.string == "(":
            depth += 1
            if following.string == "(":
                contains_double_parens = 1
        elif token.string == ")":
            depth -= 1
            if depth:
                if contains_double_parens and following.string == ")":
                    if keyword in {"in", "if", "not"}:
                        continue
                    return
                contains_double_parens -= 1
                continue
            if following.string in CLOSING_TOKENS or following.type in LINE_END_TOKENS:
                if contains_walrus and walrus_depth - 1 == depth:
                    return
                if i == start + 2 or found_and_or:
                    return
                if keyword == "in" and not (i == start + 3 and tokens[start + 2].type in LITERAL_TOKENS):
                    return
                yield "superfluous-parens", line_num, (keyword,)
            return
        elif depth == 1:
            if token.string in {",", "yield", "for"}:
                return
            if token.string in {"and", "or"}:
                found_and_or = True
            elif token.string == "else":
                yield from keyword_parentheses(tokens, i)
                return


def is_trailing_comma(tokens, index, line_start):
    """True if the comma ends a logical line that assigns, returns or yields, as in `total = 1,`."""
    line = tokens[index].start[0]
    following = index + 1
    if following >= len(tokens) or tokens[following].start[0] != line:
        return False
    while following < len(tokens) and tokens[following].start[0] == line:
        if tokens[following].type not in TRAILING_TOKENS:
            return False
        following += 1
    return any("=" in token.string or token.string in {"return", "yield"} for token in tokens[line_start:index])


@on(ast.Module)
def multiple_statements(node, module):
    reported = set()
    for parent in module.of_type(*BLOCK_HOLDERS):
        for field in BLOCK_FIELDS:
            block = getattr(parent, field, None)
            if not block:
                continue
            if field == "body" and isinstance(parent, DEFINITIONS) and docstring_node(parent) is not None:
                block = block[1:]
            previous_line = None
            for statement in block:
                line = statement.lineno
                if previous_line is None:
                    previous_line = first_previous_line(statement, parent, field)
                if previous_line == line and line not in reported and not allowed_on_one_line(statement):
                    reported.add(line)
                    yield "multiple-statements", statement, None
                previous_line = line


def first_previous_line(statement, parent, field):
    """The line Pylint compares the first statement of a block with, usually the line of the statement holding it."""
    if isinstance(parent, ast.Try) and field in {"orelse", "finalbody"}:
        return first_line_after_previous_block(field, parent)
    if isinstance(parent, ast.Module):
        return 0
    return parent.parent.lineno if isinstance(parent, ast.match_case) else parent.lineno


def body_without_docstring(definition):
    """The body as astroid holds it, without the docstring."""
    return definition.body[1:] if docstring_node(definition) is not None else definition.body


def first_line_after_previous_block(field, parent):
    """Pylint guesses the line of an `else:` or `finally:` from the end of the block before it."""
    if field == "finalbody" and parent.orelse:
        last = parent.orelse[-1].end_lineno
    elif parent.handlers and parent.handlers[-1].body:
        last = parent.handlers[-1].body[-1].end_lineno
    elif parent.body:
        last = parent.body[-1].end_lineno
    else:
        last = 0
    return last + 1 if last else 0


def allowed_on_one_line(statement):
    parent = statement.parent
    if isinstance(statement, (ast.With, ast.AsyncWith)):
        return True
    if SINGLE_LINE_IF_STMT and isinstance(parent, ast.If) and not parent.orelse:
        return True
    if SINGLE_LINE_CLASS_STMT and isinstance(parent, ast.ClassDef) and len(body_without_docstring(parent)) == 1:
        return True
    return (isinstance(statement, ast.Expr) and isinstance(parent, DEFINITIONS[1:])
            and isinstance(statement.value, ast.Constant) and statement.value.value is Ellipsis)

