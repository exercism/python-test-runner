import unittest
class CaptureTest(unittest.TestCase):
    def test_truncation(self):
        for variant in (1, 2):
            with self.subTest(f"variation #{variant}"):
                print(str(variant) * 600)
