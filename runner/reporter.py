"""Pytest hooks that collect student-facing test results."""

import pytest

from .capture import StdoutCapture
from .data import Results, Subtest, Test
from .errors import (
    format_exception_message,
    format_solution_input_error,
    format_solution_syntax_error,
    format_traceback_message,
)
from .sort import sort_by_source
from .source import SourceExtractor


class ResultsReporter:
    def __init__(self, solution_dir=None, solution_files=()):
        self.results = Results()
        self.tests = {}
        self._subtest_counts = {}
        self._source_extractor = SourceExtractor()
        self._test_sources = {}
        self.last_err = None
        self.config = None
        self.solution_dir = solution_dir
        self.solution_files = solution_files

    def pytest_configure(self, config):
        config.addinivalue_line("markers", "task(taskno): this marks the exercise task number.")
        self.config = config
        self.stdout_capture = StdoutCapture(config)

    @pytest.hookimpl(hookwrapper=True, trylast=True)
    def pytest_runtest_call(self, item):
        with self.stdout_capture.test(item):
            yield

    @pytest.hookimpl(tryfirst=True)
    def pytest_report_teststatus(self, report, config):
        # Progress letters must not enter the next unittest subtest's stdout.
        if getattr(report, "context", None) is not None:
            return "", "", ""

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, items):
        """Register task metadata and order tests by file and definition."""
        self._register_tasks(items)
        self._test_sources = {
            item.nodeid: self._source_extractor.function_source(getattr(item, "obj", None))
            for item in items
        }
        sort_by_source(items)

    def _register_tasks(self, items):
        """Retain the task markers used when reporting exercise results."""
        for item in items:
            name = '.'.join(item.nodeid.split("::")[1:])
            for mark in item.iter_markers(name='task'):
                self.tests[item.nodeid] = Test(name=name, task_id=mark.kwargs['taskno'])

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        report = outcome.get_result()
        if report.failed and call.excinfo is not None and self.solution_dir is not None:
            report._input_error_message = format_solution_input_error(
                call.excinfo.value, self.solution_dir, self.solution_files
            )

    def pytest_runtest_logreport(self, report):
        """Record one outcome and update its parent when it is a subtest."""
        state, parent = self._result_for(report)

        # Ignore successful setup and teardown stages.
        if report.passed and report.when != "call":
            return

        if report.when == "call":
            state.output = self.stdout_capture.output_for(report)

        # Keep earlier failures while still recording the parent's own output.
        if not state.is_passing():
            return

        if report.failed:
            self._record_failure(state, report)

        state.test_code = self._test_sources.get(report.nodeid, "")

        if parent is not None:
            self._update_parent(parent, state)

    def _result_for(self, report):
        """Use the parent node ID and a runtime sequence, independently of labels."""
        if report.nodeid not in self.tests:
            name = ".".join(report.nodeid.split("::")[1:])
            self.tests[report.nodeid] = Test(name=name)
        parent = self.tests[report.nodeid]

        context = getattr(report, "context", None)
        if context is None:
            return parent, None

        sequence = self._subtest_counts.get(report.nodeid, 0) + 1
        self._subtest_counts[report.nodeid] = sequence
        name = parent.name
        if context.msg is not None:
            name += f" [{context.msg}]"
        child = Subtest(name=name, task_id=parent.task_id)
        self.tests[(report.nodeid, sequence)] = child
        return child, parent

    def _record_failure(self, state, report):
        """Distinguish a failing test body from setup or teardown errors."""
        message = getattr(report, "_input_error_message", None)
        if message is None and report.longrepr:
            message = format_traceback_message(
                report.longrepr.reprtraceback, report.longrepr.reprcrash
            )
        if report.when == "call":
            state.fail(message)
        else:
            state.error(message)

    def _update_parent(self, parent, child):
        """Retain a failed parent even when later subtests pass."""
        parent.test_code = child.test_code
        if not child.is_passing():
            parent.fail(
                message="One or more variations of this test failed. Details can be found under each [variant#]."
            )

    def pytest_sessionfinish(self, session, exitstatus):
        """
        Processes the results into a report.
        """
        exitcode = pytest.ExitCode(int(exitstatus))

        # at least one of the tests has failed
        if exitcode is pytest.ExitCode.TESTS_FAILED:
            self.results.fail()

        # an error has been encountered
        elif exitcode is not pytest.ExitCode.OK:
            message = None
            if self.last_err is not None:
                message = self.last_err
            else:
                message = f"Unexpected ExitCode.{exitcode.name}: check logs for details"
            self.results.error(message)

        for test in self.tests.values():
            self.results.add(test)

    def pytest_terminal_summary(self, terminalreporter):
        """
        Report to the terminal that the reporter has run.
        """
        terminalreporter.write_sep("-", "generated results.json")

    def pytest_exception_interact(self, node, call, report):
        """
        Catch the last exception handled in case the test run itself errors.
        """
        if report.outcome == "failed":
            excinfo = call.excinfo
            if report.when == "collect" and self.solution_dir is not None:
                message = format_solution_input_error(
                    excinfo.value, self.solution_dir, self.solution_files
                )
                if message is None:
                    message = format_solution_syntax_error(
                        excinfo.value, self.solution_dir, self.solution_files
                    )
                if message is not None:
                    self.last_err = message
                    return
            self.last_err = format_exception_message(excinfo, node.name)
