import unittest


class Before(object):
    def test_source(self):
        return "helper before"


class SourceTest(unittest.TestCase):
    def test_source(self):
        self.assertTrue(True)


class After:
    def test_source(self):
        return "helper after"
