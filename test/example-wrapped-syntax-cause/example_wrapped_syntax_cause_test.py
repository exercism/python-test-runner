import unittest

from example_wrapped_syntax_cause import hello


class ExampleWrappedSyntaxCauseTest(unittest.TestCase):
    def test_hello(self):
        self.assertEqual(hello(), "Hello, World!")
