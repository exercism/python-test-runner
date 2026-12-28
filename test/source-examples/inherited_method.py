import unittest


class BaseCase(unittest.TestCase):
    def test_source(self):
        self.assertTrue(True)


class SourceTest(BaseCase):
    pass
