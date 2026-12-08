# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/stdlib.py. See NOTICE.

"""Files opened in text mode without an encoding."""
import ast

from ..astutils import dotted_name
from ..names import refers_to_builtin, resolve
from ..registry import on

PATH_METHODS = frozenset({"open", "read_text", "write_text"})
PATH_CLASSES = frozenset({"Path", "PosixPath", "WindowsPath"})


@on(ast.Call)
def unspecified_encoding(node, module):
    function = node.func
    if isinstance(function, ast.Name) and function.id == "open":
        if refers_to_builtin(function, module) or imported_from(module, "io", "open"):
            yield from check_open(node, module, mode_position=1, encoding_position=3, method="open")
    elif isinstance(function, ast.Attribute):
        if function.attr == "open" and dotted_name(function) == "io.open" and imports_module(module, "io"):
            yield from check_open(node, module, mode_position=1, encoding_position=3, method="open")
        elif function.attr in PATH_METHODS and is_path(function.value, module):
            encoding_position = {"read_text": 0, "write_text": 1}.get(function.attr, 2)
            yield from check_open(node, module, mode_position=0, encoding_position=encoding_position,
                                  method=function.attr)


def check_open(node, module, mode_position, encoding_position, method):
    mode_argument = argument(node, mode_position, "mode", module)
    mode = None if mode_argument is None else infer_mode(mode_argument, module)
    if method == "open" and mode_argument is not None and mode is None:
        return
    if mode is None or "b" not in str(mode.value):
        encoding = argument(node, encoding_position, "encoding", module)
        if encoding is None or is_none(encoding, module):
            yield "unspecified-encoding", node, None


def argument(call, position, keyword, module):
    """The argument at a position or with a keyword, including one passed in a `**{...}` dict literal."""
    if position < len(call.args):
        return call.args[position]
    for item in call.keywords:
        if item.arg == keyword:
            return item.value
    for item in call.keywords:
        if item.arg is None:
            mapping = resolve(item.value, module)
            if isinstance(mapping, ast.Dict):
                for key, value in zip(mapping.keys, mapping.values):
                    if isinstance(key, ast.Constant) and key.value == keyword:
                        return value
    return None


def infer_mode(node, module):
    """The mode's value, falling back on the default of a parameter that holds it."""
    value = resolve(node, module)
    if isinstance(value, ast.arg):
        value = parameter_default(value)
    return value if isinstance(value, ast.Constant) else None


def parameter_default(parameter):
    arguments = parameter.parent
    positional = [*arguments.posonlyargs, *arguments.args]
    defaults = [None] * (len(positional) - len(arguments.defaults)) + arguments.defaults
    for argument, default in (*zip(positional, defaults), *zip(arguments.kwonlyargs, arguments.kw_defaults)):
        if argument is parameter:
            return default
    return None


def is_none(node, module):
    value = resolve(node, module)
    return isinstance(value, ast.Constant) and value.value is None


def is_path(node, module):
    """True for a call that makes a pathlib path, as in `Path(name)`, or a name that holds one."""
    node = resolve(node, module)
    if not isinstance(node, ast.Call):
        return False
    name = dotted_name(node.func)
    if name is None:
        return False
    if "." in name:
        prefix, _, attribute = name.rpartition(".")
        return prefix == "pathlib" and attribute in PATH_CLASSES and imports_module(module, "pathlib")
    return name in PATH_CLASSES and imported_from(module, "pathlib", name)


def imports_module(module, name):
    return any(alias.name == name and alias.asname is None
               for statement in module.of_type(ast.Import) for alias in statement.names)


def imported_from(module, source, name):
    return any(statement.module == source and any(alias.name == name and alias.asname is None
                                                  for alias in statement.names)
               for statement in module.of_type(ast.ImportFrom))
