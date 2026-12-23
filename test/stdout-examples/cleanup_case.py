import unittest
import sys
class CleanupTest(unittest.TestCase):
    def test_child(self):
        with self.subTest("variation #1"):
            print("child")
            print("student stderr", file=sys.stderr)
