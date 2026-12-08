# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/strings.py. See NOTICE.

"""String literals: quotes, escapes, prefixes, implicit concatenation and strip arguments."""
import ast
import tokenize
from collections import Counter

from ..astutils import docstring_node
from ..config import CHECK_QUOTE_CONSISTENCY, CHECK_STR_CONCAT_OVER_LINE_JUMPS
from ..names import is_builtin_call, resolve
from ..registry import on
from ..values.kinds import infer_kind


ESCAPE_CHARACTERS = "abfnrtvx\n\r\t\\'\"01234567"
UNICODE_ESCAPE_CHARACTERS = "uUN"
JUNK_TOKENS = frozenset({tokenize.NEWLINE, tokenize.NL, tokenize.COMMENT})
JUNK_AND_STRING_TOKENS = JUNK_TOKENS | {tokenize.STRING}
CONTAINERS = {ast.Call: "call", ast.List: "list", ast.Set: "set", ast.Tuple: "tuple", ast.Assign: "assignment"}
DOCUMENTED = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
STRIP_METHODS = frozenset({"strip", "lstrip", "rstrip"})


@on(ast.Module)
def string_tokens(node, module):
    """Reports anomalous-backslash-in-string, inconsistent-quotes and implicit-str-concat."""
    tokens = module.tokens
    delimiters = Counter()
    followed_by_string = {}
    for index, token in enumerate(tokens):
        if token.type != tokenize.STRING:
            continue
        yield from anomalous_backslashes(token)
        if CHECK_QUOTE_CONSISTENCY and quote_chosen_freely(token.string):
            delimiters[quote_delimiter(token.string)] += 1
        following = next_token(tokens, index, JUNK_TOKENS)
        if following is not None and following.type == tokenize.STRING:
            followed_by_string[byte_position(token)] = index

    if len(delimiters) > 1:
        yield from inconsistent_quotes(tokens, delimiters.most_common(1)[0][0])
    if followed_by_string:
        yield from implicit_concatenations(tokens, followed_by_string, module)


def anomalous_backslashes(token):
    string = token.string
    quote = next((i for i, char in enumerate(string) if char in "'\""), None)
    if quote is None:
        return
    prefix = string[:quote].lower()
    if "r" in prefix:
        return
    after_prefix = string[quote:]
    quote_length = 3 if after_prefix[:3] == after_prefix[-3:] == 3 * after_prefix[0] else 1
    body = after_prefix[quote_length:-quote_length]
    body_column = token.start[1] + quote + quote_length
    index = body.find("\\")
    while index != -1:
        next_char = body[index + 1]
        if next_char not in UNICODE_ESCAPE_CHARACTERS and next_char not in ESCAPE_CHARACTERS:
            last_newline = body.rfind("\n", 0, index)
            line = token.start[0] + body.count("\n", 0, index)
            column = index + body_column if last_newline == -1 else index - last_newline - 1
            yield "anomalous-backslash-in-string", (line, column), (body[index:index + 2],)
        index = body.find("\\", index + 2)


def inconsistent_quotes(tokens, most_common):
    for token in tokens:
        if token.type != tokenize.STRING:
            continue
        delimiter = quote_delimiter(token.string)
        if delimiter != most_common and quote_chosen_freely(token.string):
            yield "inconsistent-quotes", token.start[0], (delimiter,)


def quote_delimiter(string):
    return next(char for char in string if char in "'\"")


def quote_chosen_freely(string):
    """False for triple-quoted strings, and for strings that hold the other quote character, as in "it's"."""
    delimiter = quote_delimiter(string)
    if string[string.index(delimiter):].startswith(delimiter * 3):
        return False
    other = '"' if delimiter == "'" else "'"
    return other not in string_body(string)


def string_body(string):
    """The text between the quotes, as Pylint reads it. For b"x" Pylint keeps the prefix and one quote."""
    if string[:2].lower() in {"fr", "rf"}:
        string = string[2:]
    elif string[0].lower() in {"r", "u", "f"}:
        string = string[1:]
    if string[:3] in {'"""', "'''"}:
        return string[3:-3]
    return string[1:-1]


def is_raw(string):
    for char in string:
        if char in "'\"":
            return False
        if char in "rR":
            return True
    return False


def next_token(tokens, index, ignore):
    index += 1
    while index < len(tokens) and tokens[index].type in ignore:
        index += 1
    return tokens[index] if index < len(tokens) else None


def previous_token(tokens, index, ignore):
    index -= 1
    while index >= 0 and tokens[index].type in ignore:
        index -= 1
    return tokens[index] if index >= 0 else None


def byte_position(token):
    """The token's start as (line, column in UTF-8 bytes), the way ast gives node positions."""
    line, column = token.start
    prefix = token.line[:column]
    return line, column if prefix.isascii() else len(prefix.encode())


def implicit_concatenations(tokens, followed_by_string, module):
    """Strings written next to each other in a call, list, set, tuple or assignment, where a comma may be missing."""
    for container_type, description in CONTAINERS.items():
        for container in module.of_type(container_type):
            for element in container_elements(container):
                index = followed_by_string.get((element.lineno, element.col_offset))
                if index is not None and is_implicit_concatenation(tokens, index, element):
                    yield "implicit-str-concat", element.lineno, (description,)


def container_elements(container):
    if isinstance(container, ast.Call):
        elements = container.args
    elif isinstance(container, ast.Assign):
        elements = [container.value]
    else:
        elements = container.elts
    return [element for element in elements if isinstance(element, ast.Constant) and isinstance(element.value, str)]


def is_implicit_concatenation(tokens, index, element):
    token = tokens[index]
    following = next_token(tokens, index, JUNK_TOKENS)
    if string_body(token.string) == element.value or is_raw(token.string) != is_raw(following.string):
        return False
    if following.start[0] == element.lineno:
        return True
    return CHECK_STR_CONCAT_OVER_LINE_JUMPS and not is_parenthesized(tokens, index)


def is_parenthesized(tokens, index):
    """True for a first string that opens a group of strings wrapped in their own brackets, as in `("a" "b")`."""
    before = previous_token(tokens, index, JUNK_TOKENS)
    if before is not None and before.type == tokenize.STRING:
        return False
    before = previous_token(tokens, index, JUNK_AND_STRING_TOKENS)
    if before is None or before.type != tokenize.OP or before.string != "(":
        return False
    after = next_token(tokens, index, JUNK_AND_STRING_TOKENS)
    return after is not None and after.type == tokenize.OP and after.string == ")"


@on(ast.Constant)
def redundant_u_prefix(node, module):
    if node.kind == "u" and isinstance(node.value, str) and not isinstance(node.parent, ast.JoinedStr):
        if not is_docstring(node):
            yield "redundant-u-string-prefix", (node.lineno, node.col_offset), None


def is_docstring(node):
    """True for a docstring, which astroid keeps out of the tree that Pylint's checks visit."""
    statement = node.parent
    return (isinstance(statement, ast.Expr) and isinstance(statement.parent, DOCUMENTED)
            and docstring_node(statement.parent) is node)


@on(ast.Call)
def bad_strip_call(node, module):
    """Reports a str.strip, lstrip or rstrip call whose argument repeats a character, as in `name.strip("aa")`."""
    function = node.func
    if not (isinstance(function, ast.Attribute) and function.attr in STRIP_METHODS and node.args):
        return
    receiver = string_type(function.value, module)
    if receiver is None:
        return
    argument = constant_value(node.args[0], module)
    if isinstance(argument, str) and len(argument) != len(set(argument)):
        yield "bad-str-strip-call", node, (receiver, function.attr)


def string_type(node, module):
    """'str' or 'bytes' if the node is known to be one of them, else None."""
    if is_builtin_call(node, module, "str", "bytes"):
        return node.func.id
    value = constant_value(node, module)
    if isinstance(value, (str, bytes)):
        return type(value).__name__
    kind = infer_kind(node, module)
    return kind if kind in ("str", "bytes") else None


def constant_value(node, module):
    """The value of a literal, or of a name given a literal by a plain assignment in the file, else None."""
    node = resolve(node, module)
    return node.value if isinstance(node, ast.Constant) else None
