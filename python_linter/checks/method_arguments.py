# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/classes/class_checker.py and pylint/checkers/typecheck.py. See NOTICE.

"""The first parameter of a method, and defaults before *args."""
from ..astutils import FUNCTIONS
from ..classes.bases import is_metaclass
from ..classes.members import first_parameter, method_type, owner_class
from ..registry import on


@on(*FUNCTIONS)
def method_first_argument(node, module):
    """Report a method without parameters, or a regular method whose first parameter isn't `self`."""
    klass = owner_class(node)
    if klass is None:
        return
    kind = method_type(node, module)
    if kind == "staticmethod":
        return
    arguments = node.args
    if not (arguments.args or arguments.posonlyargs or arguments.vararg or arguments.kwarg):
        yield "no-method-argument", node, (node.name,)
        return
    if kind == "classmethod" or node.name == "__class_getitem__":
        return
    if first_parameter(node) != "self" and not is_metaclass(klass, module):
        yield "no-self-argument", node, (node.name,)


@on(*FUNCTIONS)
def keyword_arg_before_vararg(node, module):
    arguments = node.args
    if arguments.vararg and arguments.defaults and (arguments.args or not arguments.posonlyargs):
        yield "keyword-arg-before-vararg", node, node.name
