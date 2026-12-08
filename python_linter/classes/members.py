# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/classes/class_checker.py and pylint/checkers/utils.py, and adapted from
# astroid's FunctionDef and ClassDef (LGPL-2.1-or-later, https://github.com/pylint-dev/astroid). See NOTICE.

"""What a class defines: its methods and what kind each one is, and where it binds a name."""
import ast

from ..astutils import FUNCTIONS, decorator_names, docstring_node, dotted_name, is_method, walk_scope
from ..module import per_file, per_node
from ..names import (
    assigned_value, binding_entry, binding_scope, local_bindings, qualified_name, resolve, single_binding,
)
from .bases import class_named, lineage

DESCRIPTORS = ("classmethod", "staticmethod")
IMPLICIT_CLASSMETHODS = frozenset({"__new__", "__init_subclass__", "__class_getitem__"})
DESCRIPTOR_DECORATORS = {"abc.abstractclassmethod": "classmethod", "abc.abstractstaticmethod": "staticmethod"}
PROPERTY_DECORATORS = frozenset({"property", "functools.cached_property", "cached_property"})
ACCESSOR_DECORATORS = (".setter", ".getter", ".deleter")
ABSTRACT_DECORATORS = frozenset({"abc.abstractmethod", "abc.abstractproperty"})


def method_type(function, module):
    """'function', 'method', 'classmethod' or 'staticmethod', as astroid's FunctionDef.type decides it."""
    for decorator in function.decorator_list:
        kind = _descriptor(decorator, module)
        if kind:
            return kind
    if owner_class(function) is None:
        return "function"
    wrapped = _wrapped_methods(module).get(function)
    if wrapped:
        return wrapped
    if function.name in IMPLICIT_CLASSMETHODS:
        return "classmethod"
    return "method"


def _descriptor(decorator, module):
    """'classmethod' or 'staticmethod' if the decorator makes one, else None."""
    if isinstance(decorator, ast.Name):
        if decorator.id in DESCRIPTORS:
            return decorator.id
        return _descriptor_aliases(module).get(decorator.id)
    name = dotted_name(decorator)
    if name in ("builtins.classmethod", "builtins.staticmethod"):
        return decorator.attr
    return DESCRIPTOR_DECORATORS.get(qualified_name(decorator, module))


def owner_class(function):
    """The class whose body defines the function, which astroid then calls a method, or None."""
    node = function.parent
    while not isinstance(node, (ast.ClassDef, *FUNCTIONS, ast.Lambda, ast.Module)):
        node = node.parent
    return node if isinstance(node, ast.ClassDef) else None


def first_parameter(function):
    """The name of the first positional parameter, or None."""
    arguments = function.args
    if arguments.posonlyargs:
        return arguments.posonlyargs[0].arg
    return arguments.args[0].arg if arguments.args else None


def class_names(klass, module):
    """Each name bound in the class body, with the node that binds it first. An import gives its statement."""
    return _index_class(klass, module)[0]


def own_methods(klass, module):
    """The class's methods by name: names whose first binding in the class body is a function."""
    return _index_class(klass, module)[1]


@per_node
def _index_class(klass, module):
    names = {}
    for name, nodes in local_bindings(klass, module).items():
        first = nodes[0]
        names[name] = first.parent if isinstance(first, ast.alias) else first
    methods = {name: node for name, node in names.items() if isinstance(node, FUNCTIONS)}
    return names, methods


@per_file
def _descriptor_aliases(module):
    """Module names that stand for staticmethod or classmethod.

    For example `STATIC = staticmethod`, or a function that returns `staticmethod(function)`.
    """
    found = {}
    for statement in module.tree.body:
        if isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Name):
            kind = statement.value.id
            names = [target.id for target in statement.targets if isinstance(target, ast.Name)]
        elif isinstance(statement, FUNCTIONS):
            calls = [child.value for child in walk_scope(statement) if isinstance(child, ast.Return)]
            kinds = {call.func.id for call in calls
                     if isinstance(call, ast.Call) and isinstance(call.func, ast.Name)}
            kind = kinds.pop() if len(kinds) == 1 and len(calls) == 1 else None
            names = [statement.name]
        else:
            continue
        if kind in DESCRIPTORS:
            found.update(dict.fromkeys(names, kind))
    return found


@per_file
def _wrapped_methods(module):
    """Methods turned into class or static methods by `name = staticmethod(name)` in the class body."""
    found = {}
    for klass in module.of_type(ast.ClassDef):
        for statement in klass.body:
            if not (isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Call)):
                continue
            call = statement.value
            if isinstance(call.func, ast.Name) and call.func.id in DESCRIPTORS and call.args:
                method = own_methods(klass, module).get(getattr(call.args[0], "id", None))
                if method is not None:
                    found[method] = call.func.id
    return found


def find_method(cls, name, module, seen=()):
    """The method defined as `name` in a class or, first to last, its bases defined in the file, or None.

    Unlike member_bindings, this finds only functions, and bases from outside the file don't stop the search.
    """
    for item in cls.body:
        if isinstance(item, FUNCTIONS) and item.name == name:
            return item
    for base in cls.bases:
        definition = class_named(base, module)
        if definition is not None and definition not in seen:
            member = find_method(definition, name, module, (*seen, cls))
            if member is not None:
                return member
    return None


def instance_class(name, module):
    """The class that a Name stands for when it reads a method's first parameter, as `self` does, or None.

    The parameter can have any name. Static and class methods don't count.
    """
    method, _ = binding_scope(name, module)
    if not (is_method(method) and method.args.args and method.args.args[0].arg == name.id
            and not {"staticmethod", "classmethod"} & set(decorator_names(method))):
        return None
    return method.parent


def self_parameter_class(arg):
    """The class of a method's first parameter, if it is called `self`, or None.

    A method with any decorator other than a property's doesn't count.
    """
    function = arg.parent.parent
    if not isinstance(function, FUNCTIONS) or not isinstance(function.parent, ast.ClassDef):
        return None
    positional = [*function.args.posonlyargs, *function.args.args]
    if not positional or positional[0] is not arg or arg.arg != "self":
        return None
    for decorator in function.decorator_list:
        name = ast.unparse(decorator)
        if name not in PROPERTY_DECORATORS and not name.endswith(ACCESSOR_DECORATORS):
            return None
    return function.parent


def member_bindings(cls, name, module, inherited=False):
    """Where the class or its bases bind `name`. With inherited=True, only the bases count, as for `super()`.

    Gives the binding entries from the first class in this file that binds it, a builtin type that has it,
    [] if no class binds it, or None if a base is unknown.
    """
    classes = lineage(cls, module)
    if classes is None:
        return None
    for klass in classes[1:] if inherited else classes:
        if isinstance(klass, type):
            if klass is not object and name in vars(klass):
                return klass
        elif name in class_bindings(klass, module):
            return class_bindings(klass, module)[name]
    return []


@per_node
def class_bindings(klass, module):
    """Every binding in a class body, as name -> [(kind, node, position)] in source order.

    The kinds are those of names.binding_entry.
    """
    return {name: sorted((binding_entry(node) for node in nodes), key=lambda entry: entry[2])
            for name, nodes in local_bindings(klass, module).items()}


def attribute_member(attribute, module):
    """For `receiver.name`, where the receiver is a class in the file or an instance of one.

    Gives (the class, the member's only binding in the class body, whether the receiver is an instance),
    or None. An instance that assigns the attribute anywhere in the class gives None.
    """
    found = _class_of(attribute.value, module)
    if found is None:
        return None
    klass, is_instance = found
    members = local_bindings(klass, module).get(attribute.attr, ())
    if len(members) != 1 or (is_instance and _assigns_attribute(klass, attribute.attr)):
        return None
    return klass, members[0], is_instance


def _class_of(receiver, module):
    """(class, whether the receiver is an instance) for a class in the file, an instance of one, or None."""
    if isinstance(receiver, ast.Call):
        found = _class_of(receiver.func, module)
        return (found[0], True) if found and not found[1] else None
    if not isinstance(receiver, ast.Name):
        return None
    binding = single_binding(receiver.id, receiver, module)
    if isinstance(binding, ast.ClassDef):
        return binding, False
    if isinstance(binding, ast.arg):
        return _class_of_first_parameter(binding)
    value = assigned_value(binding)
    return _class_of(value, module) if isinstance(value, ast.Call) else None


def _class_of_first_parameter(parameter):
    method = parameter.parent.parent
    if not isinstance(method, FUNCTIONS) or not isinstance(method.parent, ast.ClassDef):
        return None
    positional = [*method.args.posonlyargs, *method.args.args]
    if not positional or positional[0] is not parameter:
        return None
    decorators = [getattr(decorator, "id", None) for decorator in method.decorator_list]
    if "staticmethod" in decorators:
        return None
    return method.parent, "classmethod" not in decorators


def _assigns_attribute(klass, name):
    return any(isinstance(node, ast.Attribute) and node.attr == name and not isinstance(node.ctx, ast.Load)
               for node in ast.walk(klass))


def last_method(class_node, name):
    """The last method with this name in the class body itself, or None."""
    found = [node for node in class_node.body if isinstance(node, FUNCTIONS) and node.name == name]
    return found[-1] if found else None


def is_plain_class(cls, module):
    """True if calling the class gives an instance of it.

    The class has no decorators, and any metaclass is a class from this file that doesn't define `__call__`.
    """
    if cls.decorator_list:
        return False
    for keyword in cls.keywords:
        meta = resolve(keyword.value, module) if keyword.arg == "metaclass" else None
        classes = lineage(meta, module) if isinstance(meta, ast.ClassDef) else None
        if classes is None or any(not isinstance(klass, type) and "__call__" in class_bindings(klass, module)
                                  for klass in classes):
            return False
    return True


def is_abstract(function, decorators):
    """astroid's is_abstract: an abstract method, or one whose body is empty, `pass` or raises NotImplementedError.

    `decorators` holds the qualified name of each of the function's decorators.
    """
    if any(name in ABSTRACT_DECORATORS for name in decorators):
        return True
    body = function.body[1:] if docstring_node(function) else function.body
    if not body:
        return True
    first = body[0]
    if isinstance(first, ast.Raise):
        return first.exc is not None and any(
            isinstance(name, ast.Name) and name.id == "NotImplementedError" for name in ast.walk(first.exc))
    return isinstance(first, ast.Pass)
