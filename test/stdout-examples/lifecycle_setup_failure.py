import unittest
class CaptureTest(unittest.TestCase):
    def setUp(self):
        print("setup", self._testMethodName)
        if self._testMethodName == "test_first":
            raise RuntimeError("setup failed")

    def tearDown(self):
        print("teardown", self._testMethodName)

    def test_first(self):
        print("first parent")
        with self.subTest("variation #1"):
            print("first child")

    def test_second(self):
        print("second parent")
        with self.subTest("variation #1"):
            print("second child")
