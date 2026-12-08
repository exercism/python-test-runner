# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py. See NOTICE.

"""One walk over the file in astroid's order, consuming each scope's names, for all the variables checks."""
import ast
from functools import cached_property

from ...astutils import COMPREHENSIONS, FUNCTIONS
from ...lookup import lookup
from ...registry import on
from . import unused
from .annotations import annotation_names, string_annotation_names, type_comment_annotations
from .consumer import NamesConsumer
from .loop_variables import check_loop_variable
from .undefined import check_name

SCOPE_TYPES = {ast.ClassDef: "class", ast.Lambda: "lambda", ast.FunctionDef: "function",
               ast.AsyncFunctionDef: "function", **{kind: "comprehension" for kind in COMPREHENSIONS}}
LOOPS = (ast.For, ast.AsyncFor, *COMPREHENSIONS)


@on(ast.Module)
def variables(node, module):
    """undefined-variable, used-before-assignment, unused-variable and the other variables checks."""
    checker = Checker(module)
    checker.run()
    yield from checker.findings


class Checker:
    def __init__(self, module):
        self.scopes = module.scopes
        self.module = module
        self.to_consume = []
        self.findings = []
        self.postponed = "annotations" in self.scopes.future_imports
        # The linter doesn't read other modules, so any name could come from a wildcard import.
        self.has_wildcard_import = any(alias.name == "*" for statement in module.of_type(ast.ImportFrom)
                                       for alias in statement.names)
        self.reported_type_checking_scopes = {}
        self.type_annotation_names = set()
        if "type:" in module.source:
            for annotation in type_comment_annotations(module.source):
                self.type_annotation_names.update(annotation_names(annotation))
        self._lookups = {}
        self._in_loop = {}

    def add(self, symbol, node, argument):
        where = node if hasattr(node, "lineno") else self._arguments_span(node)
        self.findings.append((symbol, where, argument))

    def _arguments_span(self, node):
        """Astroid gives a function's arguments, as a whole, an empty span at the start of the line."""
        line = self.scopes.fromlineno(node)
        return (line, 0, line, 0) if isinstance(node, ast.arguments) else (line, 0)

    def run(self):
        preorder, positions = self.scopes.preorder()
        open_scopes = []
        for index, node in enumerate(preorder):
            while open_scopes and positions[open_scopes[-1]][1] <= index:
                self.leave(open_scopes.pop())
            kind = type(node)
            if kind is ast.Name:
                self.visit_name(node)
            elif kind is ast.Constant:
                if type(node.value) is str:
                    self.visit_string(node)
            elif kind is ast.Global:
                unused.check_global(self, node)
            elif kind is ast.Module or kind in SCOPE_TYPES:
                self.to_consume.append(NamesConsumer(self.scopes, node, SCOPE_TYPES.get(kind, "module")))
                open_scopes.append(node)
        while open_scopes:
            self.leave(open_scopes.pop())

    def leave(self, node):
        kind = type(node)
        if kind is ast.Module:
            unused.check_metaclasses(self, node)
            not_consumed = self.to_consume.pop().to_consume
            self.remove_exported(node, not_consumed)
            if self.module.name != "__init__":
                unused.check_imports(self, not_consumed)
        elif kind is ast.ClassDef:
            self.leave_class(node)
        elif kind in FUNCTIONS:
            unused.check_metaclasses(self, node)
            unused.leave_function(self, node, self.to_consume.pop().to_consume)
        else:
            self.to_consume.pop()

    def remove_exported(self, module, not_consumed):
        """Count the names listed in `__all__` as used."""
        definitions = self.scopes.locals(module).get("__all__")
        value = getattr(self.scopes.parent(definitions[0]), "value", None) if definitions else None
        if isinstance(value, (ast.List, ast.Tuple)):
            for element in value.elts:
                if isinstance(element, ast.Constant) and isinstance(element.value, str):
                    not_consumed.pop(element.value, None)

    def leave_class(self, node):
        """Mark names such as `six` in `class X(six.with_metaclass(ABCMeta, object))` as used."""
        for name_node in self.scopes.nodes_of_class(node, ast.Name):
            parent = name_node.parent
            if not (type(name_node.ctx) is ast.Load and isinstance(parent, ast.Call)
                    and isinstance(parent.func, ast.Attribute) and isinstance(parent.func.value, ast.Name)):
                continue
            name = parent.func.value.id
            for consumer in self.to_consume:
                if name in consumer.to_consume:
                    consumer.mark_as_consumed(name, consumer.to_consume[name])
                    break
        self.to_consume.pop()

    def visit_name(self, node):
        context = type(node.ctx)
        if context is ast.Store and not isinstance(self.scopes.assign_type(node), ast.AugAssign):
            return
        check_name(self, node, self.scopes.statement(node))
        check_loop_variable(self, node)

    def visit_string(self, node):
        self.type_annotation_names.update(string_annotation_names(self.scopes, node))

    @cached_property
    def loop_target_names(self):
        """The names that a `for` loop or a comprehension assigns as its target."""
        loops = self.scopes.nodes_of_class(self.scopes.root, (ast.For, ast.AsyncFor, ast.comprehension))
        return {name.id for loop in loops for name in ast.walk(loop.target) if isinstance(name, ast.Name)}

    def in_loop(self, function):
        """True if the function or lambda is inside a `for` loop or a comprehension."""
        found = self._in_loop.get(function)
        if found is None:
            found = self._in_loop[function] = self.scopes.first_ancestor(function, LOOPS) is not None
        return found

    def lookup(self, node):
        found = self._lookups.get(node)
        if found is None:
            found = self._lookups[node] = lookup(self.scopes, node, node.id)
        return found
