from functools import wraps
import unittest


def passthrough(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        return function(*args, **kwargs)
    return wrapped


class SourceTest(unittest.TestCase):
    @passthrough
    def test_source(self):
        self.assertTrue(True)
