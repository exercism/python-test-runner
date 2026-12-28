import unittest


class BaseCase(unittest.TestCase):
    pass


class SourceTest(BaseCase):
    def test_source(self):
        self.assertTrue(True)
