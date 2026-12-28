import unittest


class SourceTest(unittest.TestCase):
    def test_source(self):
        try:
            self.assertEqual(2 + 2, 4)
        finally:
            print("cleanup")
