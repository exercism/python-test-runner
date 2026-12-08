# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/variables.py. See NOTICE.

"""Pylint's NamesConsumer: the names of one scope that are still to be used, and those already used."""
import ast
from collections import defaultdict

from ...astutils import COMPREHENSIONS, FUNCTIONS
from . import uncertainty


class NamesConsumer:
    def __init__(self, scopes, node, scope_type):
        self.scopes = scopes
        self.node = node
        self.scope_type = scope_type
        self.to_consume = dict(scopes.locals(node))
        self.consumed = {}
        self.consumed_uncertain = defaultdict(list)
        self.names_under_always_false_test = set()
        self.names_defined_under_one_branch_only = set()
        self.if_results = {}
        self.changes = []

    def mark_as_consumed(self, name, consumed_nodes):
        """Move the nodes to `consumed`, and drop the name from `to_consume` once none are left."""
        consumed = set(consumed_nodes)
        unconsumed = [node for node in self.to_consume[name] if node not in consumed]
        self.consumed[name] = consumed_nodes
        if unconsumed:
            self.to_consume[name] = unconsumed
        else:
            del self.to_consume[name]

    def get_next_to_consume(self, node):
        """The nodes of this scope that define `node`, or None for a special case the caller handles.

        Definitions that may not have run, such as those in except blocks, go to consumed_uncertain.
        """
        scopes = self.scopes
        name = node.id
        parent = scopes.parent(node)
        found = self.to_consume.get(name)
        statement = scopes.statement(node)
        if found and isinstance(parent, ast.Assign) and parent is scopes.parent(found[0]):
            target = parent.targets[0]
            if isinstance(target, ast.Name) and target.id == name:
                found = None
        if (found and isinstance(parent, (ast.For, ast.AsyncFor)) and parent.iter is node
                and any(n is parent.target for n in found)):
            others = [definition for definition in found if definition is not parent.target]
            found = others or None
        if is_nonlocal_name(scopes, node, scopes.frame(node)) or comprehension_between_frame_and_node(scopes, node):
            return found
        if found:
            found = [n for n in found if not isinstance(scopes.statement(n), ast.ExceptHandler)
                     or scopes.parent_of(scopes.statement(n), node)]
        filters = (
            lambda nodes: uncertainty.uncertain_nodes_if_tests(self, nodes, node),
            lambda nodes: uncertainty.uncertain_nodes_in_except_blocks(scopes, nodes, node, statement),
            lambda nodes: uncertainty.uncertain_nodes_in_try_blocks_when_evaluating_finally_blocks(
                scopes, nodes, statement, name),
            lambda nodes: uncertainty.uncertain_nodes_in_try_blocks_when_evaluating_except_blocks(
                scopes, nodes, statement),
        )
        for uncertain_filter in filters:
            if not found:
                break
            uncertain = uncertain_filter(found)
            self.consumed_uncertain[name] += uncertain
            uncertain_set = set(uncertain)
            found = [n for n in found if n not in uncertain_set]
        return found


def is_nonlocal_name(scopes, node, frame):
    """True if the frame declares the name nonlocal before the node."""
    if not isinstance(frame, FUNCTIONS) or not scopes.contains(ast.Nonlocal):
        return False
    return any(isinstance(statement, ast.Nonlocal) and node.id in statement.names and is_before(statement, node)
               for statement in frame.body)


def is_before(node, reference):
    return (node.lineno, node.col_offset) < (reference.lineno, reference.col_offset)


def comprehension_between_frame_and_node(scopes, node):
    comprehension = scopes.first_ancestor(node, COMPREHENSIONS)
    return comprehension is not None and scopes.parent_of(scopes.frame(node), comprehension)
