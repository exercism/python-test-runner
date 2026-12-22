import sys
import unittest
import pytest
from runner import ResultsReporter
original = unittest.TestCase.subTest
class Observer:
    def __init__(self):
        self.stderr = []
    def pytest_runtest_logreport(self, report):
        if report.when == "call" and getattr(report, "context", None) is None:
            self.stderr.append(report.capstderr)
for _ in range(2):
    reporter = ResultsReporter()
    observer = Observer()
    assert pytest.main([sys.argv[1]], plugins=[reporter, observer]) == 0
    assert observer.stderr == ["student stderr\n"]
    assert unittest.TestCase.subTest is original
    assert "child" in [test.output for test in reporter.tests.values()]
