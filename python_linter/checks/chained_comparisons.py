# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/refactoring/refactoring_checker.py. See NOTICE.

"""`a < b and b < c` conditions, which a chained comparison `a < b < c` could replace."""
import ast
import itertools
from collections import Counter, defaultdict

from ..astutils import source
from ..graph import get_cycles, get_paths
from ..registry import on

ORDERING = {ast.Lt: "<", ast.Gt: ">", ast.Eq: "==", ast.LtE: "<=", ast.GtE: ">="}
FLIPPED = {"<": ">", "<=": ">="}
REVERSED = {">": "<", ">=": "<=", "==": "=="}
# Pylint gives up above this many operands, to stay clear of the recursion limit.
MAX_OPERANDS = 64
MAX_SUGGESTION_LENGTH = 64
# Reading one of these twice need not give the same value twice.
IMPURE = (ast.Await, ast.Call, ast.NamedExpr, ast.Yield, ast.YieldFrom)
LOOSE_EXPRESSIONS = (ast.IfExp, ast.Lambda, ast.Yield, ast.YieldFrom)


class Graph:
    """Comparisons as edges from the larger operand to the smaller, so `a < b` and `b > a` give the same edge."""

    def __init__(self):
        self.edges = defaultdict(set)
        self.symbols = {}
        self.indegree = defaultdict(int)
        self.frequency = defaultdict(int)
        self.source_count = 0
        self.constants = []


@on(ast.BoolOp)
def chained_comparison(node, module):
    if not isinstance(node.op, ast.And) or len(node.values) < 2:
        return
    segments = segment_comparisons(node)
    if segments is None:
        return
    graphs = [segment for segment in segments if isinstance(segment, Graph)]
    if any(has_cycle(graph) for graph in graphs):
        return
    rendered = []
    for segment in segments:
        if isinstance(segment, str):
            rendered.append(segment)
            continue
        paths = get_paths(segment.edges, segment.indegree, segment.frequency)
        rendered.extend(sorted(render_path(piece, segment.symbols) for path in paths
                               for piece in split_at_literal_equalities(path, segment.symbols)))
    if len(rendered) < len(node.values):
        yield "chained-comparison", node, (join_suggestion(rendered),)


def segment_comparisons(node):
    """Split the operands of `and` into runs of comparisons we can order, and the text of everything else."""
    usable = usable_operand_texts(node)
    segments = []
    pending = []
    current = Graph()
    for statement in node.values:
        if add_compare(statement, current, usable):
            continue
        if current.source_count:
            pending.append(current)
            segments.append(current)
        segments.append(render_boundary(statement))
        current = Graph()
    if current.source_count:
        pending.append(current)
        segments.append(current)
    if not pending or any(len(graph.edges) > MAX_OPERANDS for graph in pending):
        return None
    # `value == 1 and value == 2` would otherwise gain a `2 > 1` edge and look like a chain.
    if all(symbol == "==" for graph in pending for symbol in graph.symbols.values()):
        return None
    for graph in pending:
        link_constants(graph)
    return segments


def usable_operand_texts(node):
    """Texts of the operands that stand for one value. A text with a call in it counts only if it appears once."""
    counts = Counter()
    impure = set()
    for statement in node.values:
        if not isinstance(statement, ast.Compare):
            continue
        for operand in (statement.left, *statement.comparators):
            if isinstance(operand, ast.Name) or numeric_value(operand) is not None:
                continue
            text = source(operand)
            counts[text] += 1
            if any(isinstance(child, IMPURE) for child in ast.walk(operand)):
                impure.add(text)
    return {text for text, count in counts.items() if count == 1 or text not in impure}


def numeric_value(node):
    """The number an operand is written as, such as -1, or None."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = numeric_value(node.operand)
        if value is None:
            return None
        return -value if isinstance(node.op, ast.USub) else value
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    return None


def operand_value(node, constants, usable):
    if isinstance(node, ast.Name):
        return node.id
    value = numeric_value(node)
    if value is not None:
        constants.append(value)
        return value
    text = source(node)
    if text in usable and not text.isidentifier():
        return text
    return None


def add_compare(statement, graph, usable):
    """Add a comparison's edges to the graph, if every operator orders and every operand is usable."""
    if not isinstance(statement, ast.Compare):
        return False
    constants = []
    left = operand_value(statement.left, constants, usable)
    if left is None:
        return False
    operands = [left]
    operators = []
    for operator, right_node in zip(statement.ops, statement.comparators):
        symbol = ORDERING.get(type(operator))
        if symbol is None:
            return False
        right = operand_value(right_node, constants, usable)
        if right is None:
            return False
        operators.append(symbol)
        operands.append(right)
    if any(first == second for first, second in itertools.pairwise(operands)):
        return False
    graph.constants.extend(constants)
    for index, symbol in enumerate(operators):
        left, right = operands[index], operands[index + 1]
        if symbol in FLIPPED:
            symbol = FLIPPED[symbol]
            left, right = right, left
        graph.edges[left].add(right)
        graph.edges.setdefault(right, set())
        graph.symbols[(left, right)] = symbol
        graph.indegree[left] += 0
        graph.indegree[right] += 1
        graph.frequency[(left, right)] += 1
    graph.source_count += 1
    return True


def components(graph):
    """{operand: group}, where operands in one group are linked by comparisons in either direction."""
    neighbors = defaultdict(set)
    for left, rights in graph.edges.items():
        for right in rights:
            neighbors[left].add(right)
            neighbors[right].add(left)
    found = {}
    for index, start in enumerate(list(graph.edges)):
        to_visit = [start]
        while to_visit:
            operand = to_visit.pop()
            if operand in found:
                continue
            found[operand] = index
            to_visit.extend(neighbors.get(operand, ()))
    return found


def link_constants(graph):
    """Add `>` edges between the numbers of one group, so `a > 1 and a > 10` collapses to `a > 10`."""
    groups = components(graph)
    constants = sorted(graph.constants)
    while constants:
        largest = constants.pop()
        for smaller in set(constants):
            if smaller >= largest or groups.get(largest) != groups.get(smaller):
                continue
            graph.symbols[(largest, smaller)] = ">"
            graph.indegree[smaller] += 1
            graph.frequency[(largest, smaller)] += 1
            graph.edges[largest].add(smaller)
            for adjacent in graph.edges[smaller]:
                if isinstance(adjacent, str):
                    graph.edges[largest].discard(adjacent)


def has_cycle(graph):
    """Pylint reports a cycle as impossible-comparison or chained-comparison-all-equal, and skips this check."""
    by_text = {str(key): {str(value) for value in values} for key, values in graph.edges.items()}
    return bool(get_cycles(by_text))


def render_boundary(statement):
    text = source(statement)
    if isinstance(statement, LOOSE_EXPRESSIONS) or (isinstance(statement, ast.BoolOp)
                                                     and isinstance(statement.op, ast.Or)):
        return f"({text})"
    return text


def split_at_literal_equalities(path, symbols):
    """Cut a path where it passes through an equality with a number, which relates unrelated conditions."""
    start = 0
    for index in range(1, len(path) - 1):
        if isinstance(path[index], str):
            continue
        if "==" not in (symbols[path[index - 1], path[index]], symbols[path[index], path[index + 1]]):
            continue
        yield path[start:index + 1]
        start = index
    yield path[start:]


def render_path(path, symbols):
    edge_symbols = [symbols[path[index], path[index + 1]] for index in range(len(path) - 1)]
    lone_variable_first = isinstance(path[0], str) and not any(isinstance(operand, str) for operand in path[1:])
    if lone_variable_first or all(symbol == "==" for symbol in edge_symbols):
        parts = [str(path[0])]
        for index, symbol in enumerate(edge_symbols):
            parts.append(f"{symbol} {path[index + 1]}")
        return " ".join(parts)
    parts = [str(path[-1])]
    for index in range(len(path) - 1, 0, -1):
        parts.append(f"{REVERSED[symbols[path[index - 1], path[index]]]} {path[index - 1]}")
    return " ".join(parts)


def join_suggestion(parts):
    kept = []
    for part in parts:
        if kept and len(" and ".join(kept)) >= MAX_SUGGESTION_LENGTH:
            return " and ".join((*kept, "..."))
        kept.append(part)
    return " and ".join(kept)
