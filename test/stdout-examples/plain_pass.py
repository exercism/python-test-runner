import unittest
class CaptureTest(unittest.TestCase):
    def test_plain(self):
        print("unmodified\nu\n[variation #1]: student text")
        self.assertEqual(False, False)
