import unittest
class CaptureTest(unittest.TestCase):
    def test_first(self):
        print("first parent before")
        with self.subTest("variation #1"):
            print("before exception")
            raise RuntimeError("student code crashed")
        with self.subTest("variation #2"):
            print("after exception")
        print("first parent after")

    def test_second(self):
        with self.subTest("variation #1"):
            print("second child")
        print("second parent")
