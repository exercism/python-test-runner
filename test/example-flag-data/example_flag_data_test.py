import unittest

from example_flag_data import echo


class ExampleFlagDataTest(unittest.TestCase):
    def test_flag_strings_are_ordinary_data(self):
        for text in ("--tb=long", "--tb long"):
            self.assertEqual(echo(text), text)
