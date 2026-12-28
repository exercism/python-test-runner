"""Labels describe rounds; runtime identity must keep repeated labels distinct."""
import unittest

import pytest

from example_runtime_subtests import echo


class RuntimeTest(unittest.TestCase):
    @pytest.mark.task(taskno=1)
    def test_repeated_labels(self):
        with self.subTest("round (same label)", items=[1]):
            print("first child")
            self.assertEqual(echo(1), 2)
        with self.subTest("round (same label)", items=[2]):
            print("second child")
            self.assertEqual(echo(2), 2)
        print("parent after")

    @pytest.mark.task(taskno=2)
    def test_other_labels(self):
        with self.subTest("plain label", items=[]):
            print("named child")
            self.assertEqual(echo(3), 3)
        with self.subTest(items=[]):
            print("unnamed child")
            self.assertEqual(echo(4), 4)
        print("other parent after")


@pytest.mark.task(taskno=3)
def test_native_rounds(subtests):
    with subtests.test("round (same label)", items=[1]):
        print("native first child")
        assert echo(1) == 2
    with subtests.test("round (same label)", items=[2]):
        print("native second child")
        assert echo(2) == 2
    print("native parent after")
