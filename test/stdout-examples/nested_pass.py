import unittest
class CaptureTest(unittest.TestCase):
    def test_nested(self):
        with self.subTest("variation #1"):
            print("outer before")
            with self.subTest("variation #2"):
                print("inner")
                self.assertFalse(False)
            print("outer after")
        print("parent")
