import unittest


class SourceTest(unittest.TestCase):
    def test_source(self):
        value = 2
        if value == 2:
            self.assertTrue(True)
        else:
            self.fail("unexpected value")
