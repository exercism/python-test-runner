import unittest
class CaptureTest(unittest.TestCase):
    def test_after(self):
        with self.subTest("variation #1"):
            print("child")
        print("after child")
        self.fail("parent failure")
