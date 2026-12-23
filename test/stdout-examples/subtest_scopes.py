import unittest
import pytest
class CaptureTest(unittest.TestCase):
    @pytest.mark.task(taskno=2)
    def test_scopes(self):
        print("before")
        with self.subTest("variation #1"):
            print("passing")
        print("between")
        with self.subTest("variation #2"):
            self.fail("silent failure")
        with self.subTest("variation #3"):
            print("user text\nu\n[variation #2]: still student text")
            self.fail("printed failure")
        with self.subTest("variation #4"):
            print("last", end="")
        print("after")
