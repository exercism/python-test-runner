import unittest

from solution import hello


class ErrorTest(unittest.TestCase):
    def test_os_error(self):
        hello("os")

    def test_eof_error(self):
        hello("eof")
