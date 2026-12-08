# Licensed under the GPL: https://www.gnu.org/licenses/old-licenses/gpl-2.0.html
# Derived from Pylint's pylint/checkers/utils.py (SPECIAL_METHODS_PARAMS). See NOTICE.

"""The special methods Pylint knows, with how many parameters each takes after `self`."""

# None means any number of parameters.
PARAMETERS = {
    None: ("__new__", "__init__", "__call__", "__init_subclass__"),
    0: ("__del__", "__repr__", "__str__", "__bytes__", "__hash__", "__bool__", "__dir__", "__len__",
        "__length_hint__", "__iter__", "__reversed__", "__neg__", "__pos__", "__abs__", "__invert__", "__complex__",
        "__int__", "__float__", "__index__", "__trunc__", "__floor__", "__ceil__", "__enter__", "__aenter__",
        "__getnewargs_ex__", "__getnewargs__", "__getstate__", "__reduce__", "__copy__", "__unicode__",
        "__nonzero__", "__await__", "__aiter__", "__anext__", "__fspath__", "__subclasses__"),
    1: ("__format__", "__lt__", "__le__", "__eq__", "__ne__", "__gt__", "__ge__", "__getattr__", "__getattribute__",
        "__delattr__", "__delete__", "__instancecheck__", "__subclasscheck__", "__getitem__", "__missing__",
        "__delitem__", "__contains__", "__add__", "__sub__", "__mul__", "__truediv__", "__floordiv__",
        "__rfloordiv__", "__mod__", "__divmod__", "__lshift__", "__rshift__", "__and__", "__xor__", "__or__",
        "__radd__", "__rsub__", "__rmul__", "__rtruediv__", "__rmod__", "__rdivmod__", "__rpow__", "__rlshift__",
        "__rrshift__", "__rand__", "__rxor__", "__ror__", "__iadd__", "__isub__", "__imul__", "__itruediv__",
        "__ifloordiv__", "__imod__", "__ilshift__", "__irshift__", "__iand__", "__ixor__", "__ior__", "__ipow__",
        "__setstate__", "__reduce_ex__", "__deepcopy__", "__cmp__", "__matmul__", "__rmatmul__", "__imatmul__",
        "__div__"),
    2: ("__setattr__", "__get__", "__set__", "__setitem__", "__set_name__"),
    3: ("__exit__", "__aexit__"),
    (0, 1): ("__round__",),
    (1, 2): ("__pow__",),
}
SPECIAL_METHODS = {name: count for count, names in PARAMETERS.items() for name in names}
