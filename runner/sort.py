"""Order collected pytest items by file and source location."""


def sort_by_source(items):
    """Keep collected file order, then use pytest's source locations within each file.

    Stable sorting preserves parameter order when locations are shared.
    Items without a source line follow located items in their collected order.
    """
    file_order = {}
    for item in items:
        file_order.setdefault(item.path, len(file_order))

    def source_order(item):
        line = item.location[1]
        return file_order[item.path], line if line is not None else float("inf")

    items.sort(key=source_order)
