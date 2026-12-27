import unittest

from solution import hello


class InputTest(unittest.TestCase):
    def test_hello(self):
        with self.subTest("variation #1"):
            self.assertEqual(hello(), "Hello, World!")
        with self.subTest("variation #2"):
            self.assertEqual(2 + 2, 4)


def test_native(subtests):
    with subtests.test("variation #1"):
        assert hello() == "Hello, World!"
    with subtests.test("variation #2"):
        assert 2 + 2 == 4
