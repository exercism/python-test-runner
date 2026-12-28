import unittest

from example_failure_then_success import answer


class ExampleFailureThenSuccessTest(unittest.TestCase):
    def test_failure(self):
        self.assertEqual(answer(), 2)

    def test_later_success(self):
        self.assertEqual(answer(), 1)
