import unittest
from example_source_order import echo


class SecondFileTest(unittest.TestCase):
    def test_z_third_definition(self):
        self.assertEqual(echo("third"), "third")

    def test_a_fourth_definition(self):
        self.assertEqual(echo("fourth"), "fourth")
