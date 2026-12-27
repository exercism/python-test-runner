import unittest

from solution import hello


class InputTest(unittest.TestCase):
    def test_hello(self):
        self.assertEqual(hello(), "Hello, World!")
