import unittest

from solution import hello


class SetupTest(unittest.TestCase):
    def setUp(self):
        hello()

    def test_hello(self):
        pass


class TeardownTest(unittest.TestCase):
    def test_hello(self):
        pass

    def tearDown(self):
        hello()
