# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/graph.py. See NOTICE.

"""Cycles and covering paths in the graph of comparisons that chained-comparison builds."""


def get_cycles(graph):
    """Every cycle in a graph given as {vertex: set of vertices}, each starting at its smallest vertex."""
    result = []
    for vertex in list(graph):
        _get_cycles(graph, [], set(), result, vertex)
    return result


def _get_cycles(graph, path, visited, result, vertex):
    if vertex in path:
        cycle = [vertex]
        for node in path[::-1]:
            if node == vertex:
                break
            cycle.insert(0, node)
        start = cycle.index(min(cycle))
        cycle = cycle[start:] + cycle[:start]
        if cycle not in result:
            result.append(cycle)
        return
    path.append(vertex)
    for node in graph.get(vertex, ()):
        if node not in visited:
            _get_cycles(graph, path, visited, result, node)
            visited.add(node)
    path.pop()


def get_paths(graph, indegree, frequency):
    """The fewest paths that cover every edge of the graph."""
    to_visit = {node for node in indegree if indegree[node] == 0}
    paths = set()
    while to_visit:
        symbols_in_longest = {}
        nodes_in_longest = {}
        for root in to_visit:
            _count_nodes(root, graph, symbols_in_longest, nodes_in_longest, frequency)
        path = []
        start = _longest_path_item(to_visit, symbols_in_longest, nodes_in_longest)
        to_visit.remove(start)
        _get_path(path, graph, start, to_visit, frequency, symbols_in_longest, nodes_in_longest)
        for index, item in enumerate(path):
            for earlier in path[:index]:
                frequency[(earlier, item)] = max(frequency.get((earlier, item), 0) - 1, 0)
        path = _strip_path(path)
        if len(path) > 1:
            paths.add(tuple(path))
    return sorted(paths, key=str)


def _longest_path_item(items, symbols_in_longest, nodes_in_longest):
    """The root of the longest path: the most variables, then the most operands, then the largest text."""
    return max(items, key=lambda item: (symbols_in_longest[item], nodes_in_longest[item], str(item)))


def _get_path(path, graph, node, to_visit, frequency, symbols_in_longest, nodes_in_longest):
    path.append(node)
    adjacent = {item for item in graph[node] if frequency.get((node, item), 0) != 0}
    if not adjacent:
        return
    next_item = _longest_path_item(adjacent, symbols_in_longest, nodes_in_longest)
    _get_path(path, graph, next_item, to_visit, frequency, symbols_in_longest, nodes_in_longest)
    if len(adjacent) >= 2 or frequency.get((node, next_item), 0) >= 2:
        to_visit.add(node)


def _count_nodes(node, graph, symbols_in_longest, nodes_in_longest, frequency):
    if node in symbols_in_longest and node in nodes_in_longest:
        return symbols_in_longest[node], nodes_in_longest[node]
    adjacent = [item for item in graph[node] if frequency.get((node, item), 0) != 0]
    own_symbols = 1 if isinstance(node, str) else 0
    if not adjacent:
        most_symbols, most_nodes = own_symbols, 1
    else:
        counts = [_count_nodes(item, graph, symbols_in_longest, nodes_in_longest, frequency) for item in adjacent]
        most_symbols = max(count[0] for count in counts) + own_symbols
        most_nodes = max(count[1] for count in counts) + 1
    symbols_in_longest[node] = most_symbols
    nodes_in_longest[node] = most_nodes
    return most_symbols, most_nodes


def _strip_path(path):
    """Drop the numbers at either end of a path that only compare with other numbers: [a, 3, 0] becomes [a, 3]."""
    low, high = 0, len(path) - 1
    if path and is_number(path[0]):
        while low < len(path) - 1 and is_number(path[low]) and is_number(path[low + 1]):
            low += 1
    if path and is_number(path[-1]):
        while high > 0 and high > low and is_number(path[high]) and is_number(path[high - 1]):
            high -= 1
    return path[low:high + 1]


def is_number(operand):
    return isinstance(operand, (int, float))
