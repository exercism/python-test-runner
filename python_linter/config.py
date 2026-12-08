# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""The settings from the Python analyzer's .pylintrc that the checks use, with Pylint's defaults for the rest."""
import re

BAD_NAMES = frozenset({"x", "y", "i", "l", "a", "b", "j", "o", "z"})
BAD_NAME_PATTERNS = (re.compile(r"^.{1,2}$"),)
GOOD_NAMES = frozenset({"main"})
DOCSTRING_MIN_LENGTH = 5

DEFINING_ATTR_METHODS = ("__init__", "__new__", "setUp")
EXCLUDE_PROTECTED = frozenset({"_asdict", "_fields", "_replace", "_source", "_make"})

MAX_ARGS = 5
MAX_POSITIONAL_ARGUMENTS = 5
MAX_ATTRIBUTES = 7
MAX_BOOL_EXPR = 5
MAX_BRANCHES = 12
MIN_PUBLIC_METHODS = 2
MAX_NESTED_BLOCKS = 5

BAD_FUNCTIONS = frozenset({"map", "filter"})
NEVER_RETURNING_FUNCTIONS = frozenset({"sys.exit", "argparse.parse_error"})

DUMMY_VARIABLES = re.compile(r"^\*{0,2}(_$|unused_|dummy_)")
IGNORED_ARGUMENT_NAMES = re.compile(r"_.*|^ignored_|^unused_")
REDEFINING_BUILTINS_MODULES = frozenset({"six", "six.moves", "past.builtins", "future.builtins", "functools"})
CALLBACKS = ("cb_", "_cb")

INDENT_STRING = "    "
SINGLE_LINE_IF_STMT = True
SINGLE_LINE_CLASS_STMT = False
MIXIN_CLASS_PATTERN = re.compile(r".*[Mm]ixin")
CHECK_QUOTE_CONSISTENCY = True
CHECK_STR_CONCAT_OVER_LINE_JUMPS = True
KNOWN_SIDE_EFFECTS_ONLY_FUNCTIONS = {"reverse": "reversed", "sort": "sorted"}

NAMING_STYLES = {
    "module": "snake_case", "const": "UPPER_CASE", "class": "PascalCase", "function": "snake_case",
    "method": "snake_case", "attr": "snake_case", "argument": "snake_case", "variable": "snake_case",
    "class_attribute": "any", "class_const": "UPPER_CASE", "inlinevar": "snake_case",
}
PROPERTY_CLASSES = frozenset({"abc.abstractproperty", "cached_property.cached_property",
                              "cached_property.threaded_cached_property", "cached_property.cached_property_with_ttl",
                              "cached_property.threaded_cached_property_with_ttl"})
