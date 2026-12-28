import unittest

from example_wrapped_syntax_context import hello


class ExampleWrappedSyntaxContextTest(unittest.TestCase):
    def test_hello(self):
        self.assertEqual(hello(), "Hello, World!")
