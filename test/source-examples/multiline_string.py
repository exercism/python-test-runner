import unittest


class SourceTest(unittest.TestCase):
    def test_source(self):
        text = """first
second
"""
        self.assertIn("second", text)
