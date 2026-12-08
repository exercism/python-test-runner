# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""Files, locks and other resources opened outside a `with` statement."""
import ast

from ..astutils import FUNCTIONS, frame_of
from ..lookup import are_exclusive
from ..names import last_assigned_value, meaning
from ..registry import on

REPLACEABLE_BY_WITH = frozenset({
    "threading.lock.acquire", "threading._RLock.acquire", "threading.Semaphore.acquire",
    "multiprocessing.managers.BaseManager.start", "multiprocessing.managers.SyncManager.start",
})
RETURNING_CONTEXT_MANAGERS = frozenset({
    "_io.open", "pathlib.Path.open", "codecs.open", "urllib.request.urlopen", "tempfile.NamedTemporaryFile",
    "tempfile.SpooledTemporaryFile", "tempfile.TemporaryDirectory", "zipfile.ZipFile", "zipfile.PyZipFile",
    "zipfile.ZipFile.open", "zipfile.PyZipFile.open", "tarfile.TarFile", "tarfile.TarFile.open",
    "multiprocessing.context.BaseContext.Pool", "subprocess.Popen",
})
# The names astroid gives these. It leaves `tempfile.TemporaryFile` out, because it finds two definitions.
FUNCTION_NAMES = {
    "builtins.open": "_io.open",
    "io.open": "_io.open",
    "tarfile.open": "tarfile.TarFile.open",
    "multiprocessing.Pool": "multiprocessing.context.BaseContext.Pool",
}
INSTANCE_TYPES = {
    "threading.Lock": "threading.lock",
    "threading.RLock": "threading._RLock",
    "threading.BoundedSemaphore": "threading.Semaphore",
}
# The last part of every name above. A file that calls none of these needs no walk.
CALLED_NAMES = frozenset({
    "open", "urlopen", "NamedTemporaryFile", "SpooledTemporaryFile", "TemporaryDirectory", "ZipFile", "PyZipFile",
    "TarFile", "Pool", "Popen", "acquire", "start",
})
CONTEXT_MANAGER_DECORATORS = frozenset({"contextlib.contextmanager"})
SEQUENCES = (ast.Tuple, ast.List, ast.Set)


@on(ast.Module)
def consider_using_with(node, module):
    """Follow Pylint's walk through the file, which remembers the resources assigned to names in each scope."""
    if not any(called_last_name(call) in CALLED_NAMES for call in module.of_type(ast.Call)):
        return []
    walker = Resources(module)
    walker.visit(node)
    walker.report(walker.stacks[ast.Module])
    return walker.findings


class Resources:
    def __init__(self, module):
        self.module = module
        self.stacks = {ast.FunctionDef: {}, ast.ClassDef: {}, ast.Module: {}}
        self.findings = []

    def visit(self, node):
        if isinstance(node, ast.Assign):
            self.assign(node)
        elif isinstance(node, ast.Call):
            self.call(node)
        elif isinstance(node, ast.With):
            self.use_in_with(node)
        for child in children_in_order(node):
            self.visit(child)
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            stack = self.stacks[type(node)]
            self.report(stack)
            stack.clear()

    def report(self, stack):
        self.findings.extend(("consider-using-with", call, None) for call in stack.values())

    def stack_for(self, node):
        frame = frame_of(node, lambdas=True)
        if isinstance(frame, FUNCTIONS):
            return self.stacks[ast.FunctionDef]
        if isinstance(frame, ast.ClassDef):
            return self.stacks[ast.ClassDef]
        return self.stacks[ast.Module]

    def assign(self, node):
        if inside_context_manager(node, self.module):
            return
        target = node.targets[0]
        if isinstance(target, SEQUENCES):
            if not isinstance(node.value, SEQUENCES):
                return
            pairs = zip(target.elts, node.value.elts)
        else:
            pairs = [(target, node.value)]
        for assignee, value in pairs:
            if not (isinstance(value, ast.Call) and isinstance(assignee, (ast.Name, ast.Attribute))
                    and called_name(value, self.module) in RETURNING_CONTEXT_MANAGERS):
                continue
            stack = self.stack_for(node)
            name = assignee.id if isinstance(assignee, ast.Name) else assignee.attr
            existing = stack.get(name)
            if existing is not None and not are_exclusive(node, existing):
                self.findings.append(("consider-using-with", existing, None))
            stack[name] = value

    def call(self, node):
        if inside_context_manager(node, self.module) or in_return(node):
            return
        if any(node is call for call in self.stack_for(node).values()):
            return
        name = called_name(node, self.module)
        could_use_with = name in REPLACEABLE_BY_WITH or (
            name in RETURNING_CONTEXT_MANAGERS and not in_with_items(node))
        if could_use_with and not released_by_exit_stack(node):
            self.findings.append(("consider-using-with", node, None))

    def use_in_with(self, node):
        for item in node.items:
            if isinstance(item.context_expr, ast.Name):
                for stack in self.stacks.values():
                    if item.context_expr.id in stack:
                        del stack[item.context_expr.id]
                        break


def children_in_order(node):
    """The children of a node in astroid's order, which puts decorators first."""
    children = list(ast.iter_child_nodes(node))
    if not isinstance(node, (*FUNCTIONS, ast.ClassDef)):
        return children
    decorators = node.decorator_list
    return [*decorators, *(child for child in children if not any(child is item for item in decorators))]


def called_last_name(call):
    function = call.func
    if isinstance(function, ast.Attribute):
        return function.attr
    return function.id if isinstance(function, ast.Name) else None


def called_name(call, module):
    """The name astroid gives to what a call calls, such as '_io.open' or 'pathlib.Path.open', or None."""
    function = call.func
    if isinstance(function, ast.Attribute):
        instance = instance_type(function.value, module)
        if instance is not None:
            return f"{instance}.{function.attr}"
    name = meaning(function, module)
    return FUNCTION_NAMES.get(name, name) if isinstance(name, str) else None


def instance_type(node, module):
    """The class of an object created by a call in the file, such as 'pathlib.Path' for `Path(name)`."""
    if isinstance(node, ast.Name):
        node = last_assigned_value(node, module)
    elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "self":
        node = attribute_value(node)
    if not isinstance(node, ast.Call):
        return None
    name = meaning(node.func, module)
    return INSTANCE_TYPES.get(name, name) if isinstance(name, str) else None


def attribute_value(attribute):
    """The value of `self.name`, if the class assigns it exactly once."""
    class_node = attribute.parent
    while class_node is not None and not isinstance(class_node, ast.ClassDef):
        class_node = class_node.parent
    if class_node is None:
        return None
    values = [statement.value for statement in ast.walk(class_node) if isinstance(statement, ast.Assign)
              for target in statement.targets
              if isinstance(target, ast.Attribute) and target.attr == attribute.attr
              and isinstance(target.value, ast.Name) and target.value.id == "self"]
    return values[0] if len(values) == 1 else None


def inside_context_manager(node, module):
    frame = frame_of(node, lambdas=True)
    return isinstance(frame, FUNCTIONS) and (frame.name == "__enter__" or any(
        resolved_decorator(decorator, module) in CONTEXT_MANAGER_DECORATORS for decorator in frame.decorator_list))


def resolved_decorator(decorator, module):
    return meaning(decorator.func if isinstance(decorator, ast.Call) else decorator, module)


def in_return(node):
    frame = frame_of(node, lambdas=True)
    node = node.parent
    while node is not frame:
        if isinstance(node, ast.Return):
            return True
        node = node.parent
    return False


def in_with_items(node):
    """True if the nearest `with` around the call has it among its items, as Pylint judges by line numbers."""
    frame = frame_of(node, lambdas=True)
    current = node
    while current is not frame:
        if isinstance(current, (ast.With, ast.AsyncWith)):
            first, last = current.items[0].context_expr, current.items[-1].context_expr
            return first.lineno <= node.lineno <= last.end_lineno
        current = current.parent
    return False


def released_by_exit_stack(node):
    parent = node.parent
    return (isinstance(parent, ast.Call) and isinstance(parent.func, ast.Attribute)
            and parent.func.attr == "enter_context")
