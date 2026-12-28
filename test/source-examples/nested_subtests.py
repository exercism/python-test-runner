import unittest


class SourceTest(unittest.TestCase):
    def test_source(self):
        for value in (1, 2):
            with self.subTest(value=value):
                self.assertEqual(
                    value + 1,
                    1 + value,
                )
