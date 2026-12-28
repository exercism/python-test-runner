import unittest

from example_suppressed_syntax_context import hello


class ExampleSuppressedSyntaxContextTest(unittest.TestCase):
    def test_hello(self):
        self.assertEqual(hello(), "Hello, World!")
