# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# See NOTICE.

"""The checks, listed by the kind of syntax node each one looks at."""
import importlib
import pkgutil
from collections import defaultdict

HANDLERS = defaultdict(list)


def on(*node_types):
    """Register a check to run on every node of the given ast types.

    The check takes (node, module) and yields (symbol, where, arguments).
    `where` is the node the finding is about, a line number, or a (line, column) pair.
    `arguments` fills the %s places in the message's text in messages.py: a tuple, one value, or None.
    """
    def register(check):
        for node_type in node_types:
            HANDLERS[node_type].append(check)
        return check
    return register


def load_checks():
    from . import checks
    for info in pkgutil.iter_modules(checks.__path__):
        importlib.import_module(f"{checks.__name__}.{info.name}")
