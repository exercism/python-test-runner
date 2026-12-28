"""The configured first file must finish before the second file starts.

Its methods deliberately occur later in this file than the methods in the
second file. Sorting all files by line number would run the second file first.
Method names also oppose definition order to catch unittest's default sorting.
"""
import unittest

from example_source_order import echo


class FirstFileTest(unittest.TestCase):
    def test_z_first_definition(self):
        self.assertEqual(echo("first"), "first")

    def test_a_second_definition(self):
        self.assertEqual(echo("second"), "second")
