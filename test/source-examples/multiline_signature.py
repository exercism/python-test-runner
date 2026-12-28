import unittest


class SourceTest(unittest.TestCase):
    def test_source(
        self,
        value: dict[str, int] | None = None,
    ):
        # Keep comments at the beginning of the body.
        self.assertTrue(value is None)
