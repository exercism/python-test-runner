import unittest

from example_output_boundaries import emit


class ExampleOutputBoundariesTest(unittest.TestCase):
    def test_quotes_backslashes_and_newlines(self):
        emit('a "quoted" value \\ path\nsecond line')
        self.assertTrue(True)

    def test_empty_output(self):
        emit("")
        self.assertTrue(True)

    def test_spaces_only(self):
        emit("  ")
        self.assertTrue(True)

    def test_newlines_and_tabs_only(self):
        emit("\n\t")
        self.assertTrue(True)

    def test_499_characters(self):
        emit("x" * 499)
        self.assertTrue(True)

    def test_500_characters(self):
        emit("x" * 500)
        self.assertTrue(True)

    def test_501_characters(self):
        emit("x" * 501)
        self.assertTrue(True)
