# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/unicode.py. See NOTICE.

"""The SUB control character written into the source as it is."""
import ast

from ..registry import on

SUB = "\x1a"


@on(ast.Module)
def invalid_character_sub(node, module):
    if SUB not in module.source:
        return
    for number, line in enumerate(module.source.split("\n"), start=1):
        # Pylint skips a character at the very start of a line.
        column = line.find(SUB, 1)
        while column != -1:
            yield "invalid-character-sub", (number, column + 1, number, column + 2), None
            column = line.find(SUB, column + 1)
