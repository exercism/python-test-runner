# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Adapted from astroid's rebuilder.py and builder.py (LGPL-2.1-or-later, https://github.com/pylint-dev/astroid).
# See NOTICE.

"""The names each scope binds, with their binding nodes in the order astroid's rebuilder adds them."""
import ast

from .astutils import SCOPES

# Fields that hold names, flags or operators. The other fields hold child nodes.
NON_NODE_FIELDS = frozenset({"ctx", "op", "ops", "id", "attr", "arg", "name", "names", "module", "level", "rest",
                             "type_comment", "kind", "conversion", "is_async", "is_lazy", "simple", "type_ignores", "tag",
                             "kwd_attrs"})
_NODE_FIELDS = {ast.Constant: (), ast.MatchSingleton: ()}
# astroid binds these in every class body before anything else.
CLASS_IMPLICIT_LOCALS = ("__module__", "__qualname__", "__annotations__")


def build_locals(scopes):
    """Fill the locals of every scope of the file."""
    _LocalsBuilder(scopes).build()


def generic_children(node):
    kind = type(node)
    fields = _NODE_FIELDS.get(kind)
    if fields is None:
        fields = _NODE_FIELDS[kind] = tuple(field for field in kind._fields if field not in NON_NODE_FIELDS)
    found = []
    for field in fields:
        value = getattr(node, field, None)
        if type(value) is list:
            found.extend(item for item in value if item is not None)
        elif isinstance(value, ast.AST):
            found.append(value)
    return found


def bound_name(node):
    """The name that a binding node binds."""
    if isinstance(node, ast.arg):
        return node.arg
    return node.id


class _LocalsBuilder:
    """Fill each scope's locals in the order astroid's rebuilder adds them."""

    def __init__(self, scopes):
        self.scopes = scopes
        self.globals = []
        self.import_froms = []

    def build(self):
        self.visit(self.scopes.root)
        for node, global_names in self.import_froms:
            self.add_import_from(node, global_names)

    def set_local(self, owner, name, node):
        self.scopes.locals(owner).setdefault(name, []).append(node)

    def owner(self, node):
        """The scope that a binding stores its name in, found from the binding's parent."""
        scopes = self.scopes
        current = scopes.parent(node)
        while not isinstance(current, SCOPES):
            if isinstance(current, ast.NamedExpr):
                return scopes.frame(current)
            current = scopes.parent(current)
        return current

    def save_assignment(self, node):
        name = bound_name(node)
        if self.globals and name in self.globals[-1]:
            self.set_local(self.scopes.root, name, node)
        else:
            self.set_local(self.owner(node), name, node)

    def named(self, owner, name):
        node = ast.Name(id=name, ctx=ast.Store(), lineno=owner.lineno, col_offset=owner.col_offset,
                        end_lineno=owner.end_lineno, end_col_offset=owner.end_col_offset)
        node.parent = owner
        self.scopes._names[owner] = node
        self.save_assignment(node)

    def visit_all(self, nodes):
        for node in nodes:
            if node is not None:
                self.visit(node)

    def visit(self, node):
        method = getattr(self, "visit_" + type(node).__name__, None)
        if method:
            method(node)
        else:
            self.visit_all(generic_children(node))

    def visit_Module(self, node):
        self.visit_all(node.body)

    def visit_FunctionDef(self, node):
        self.globals.append({})
        self.visit_all(node.decorator_list)
        self.visit_all([node.returns, node.args, *node.body, *node.type_params])
        self.globals.pop()
        self.set_local(self.owner(node), node.name, node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        for name in CLASS_IMPLICIT_LOCALS:
            implicit = ast.Constant(value=None)
            implicit.parent = node
            self.set_local(node, name, implicit)
        metaclass = [keyword.value for keyword in node.keywords if keyword.arg == "metaclass"]
        keywords = [keyword for keyword in node.keywords if keyword.arg != "metaclass"]
        self.visit_all([*metaclass[:1], *node.decorator_list, *node.bases, *node.body, *keywords, *node.type_params])
        self.set_local(self.owner(node), node.name, node)

    def visit_arguments(self, node):
        annotations = [argument.annotation for argument in node.args]
        self.visit_all([*node.args, *node.defaults])
        self.visit_all([special.annotation for special in (node.vararg, node.kwarg) if special])
        self.visit_all([*node.kwonlyargs, *node.kw_defaults, *annotations])
        self.visit_all([argument.annotation for argument in node.kwonlyargs])
        self.visit_all([*node.posonlyargs, *[argument.annotation for argument in node.posonlyargs]])
        owner = self.scopes.parent(node)
        for special in (node.vararg, node.kwarg):
            if special:
                self.set_local(owner, special.arg, node)

    def visit_arg(self, node):
        self.save_assignment(node)

    def visit_Name(self, node):
        if type(node.ctx) is not ast.Load:
            self.save_assignment(node)

    def visit_With(self, node):
        for item in node.items:
            self.visit_all([item.context_expr, item.optional_vars])
        self.visit_all(node.body)

    visit_AsyncWith = visit_With

    def visit_Dict(self, node):
        for key, value in zip(node.keys, node.values):
            self.visit_all([value, key])

    def visit_ExceptHandler(self, node):
        self.visit_all([node.type])
        if node.name:
            self.named(node, node.name)
        self.visit_all(node.body)

    def visit_MatchAs(self, node):
        self.visit_all([node.pattern])
        if node.name:
            self.named(node, node.name)

    def visit_MatchStar(self, node):
        if node.name:
            self.named(node, node.name)

    def visit_MatchMapping(self, node):
        self.visit_all([*node.keys, *node.patterns])
        if node.rest:
            self.named(node, node.rest)

    def visit_TypeVar(self, node):
        self.named(node, node.name)
        self.visit_all([getattr(node, "bound", None), node.default_value])

    visit_ParamSpec = visit_TypeVarTuple = visit_TypeVar

    def visit_TypeAlias(self, node):
        self.visit_all([node.name, *node.type_params, node.value])

    def visit_Global(self, node):
        if self.globals:
            for name in node.names:
                self.globals[-1].setdefault(name, []).append(node)

    def visit_Import(self, node):
        for alias in node.names:
            name = (alias.asname or alias.name).split(".")[0]
            if self.globals and name in self.globals[-1]:
                self.set_local(self.scopes.root, name, node)
            else:
                self.set_local(self.owner(node), name, node)

    def visit_ImportFrom(self, node):
        self.import_froms.append((node, self.globals[-1] if self.globals else {}))

    def add_import_from(self, node, global_names):
        if node.module == "__future__":
            self.scopes.future_imports.update(alias.name for alias in node.names)
        for alias in node.names:
            if alias.name == "*":
                continue
            name = alias.asname or alias.name
            owner = self.scopes.root if name in global_names else self.owner(node)
            bindings = self.scopes.locals(owner).setdefault(name, [])
            bindings.append(node)
            bindings.sort(key=self.scopes.fromlineno)
