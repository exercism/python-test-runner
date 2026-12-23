"""Associate unittest stdout with the test or subtest that produced it."""
from contextlib import contextmanager
from dataclasses import dataclass, field
import unittest


@dataclass
class _SubtestOutput:
    chunks: list[str] = field(default_factory=list)
    reported: bool = False


class StdoutCapture:
    """Drain pytest capture at unittest subtest boundaries, before reporting.

    Pytest's unittest subtest reports don't capture stdout independently. Read
    the capture manager while the test is running rather than parsing progress
    letters out of the parent's combined output. Pytest-native subtests keep
    their own capture and do not need this adapter.
    """

    def __init__(self, config):
        self._manager = config.pluginmanager.getplugin("capturemanager")
        self._nodeid = None
        self._stderr = []
        self._parent_chunks = {}
        self._frames = []
        self._reporting = None
        self._original_subtest = unittest.TestCase.subTest
        capture = self

        @contextmanager
        def subtest(testcase, *args, **kwargs):
            inner = capture._original_subtest(testcase, *args, **kwargs)
            if capture._nodeid is None:
                with inner:
                    yield
                return

            capture._drain_current()
            frame = _SubtestOutput()
            capture._frames.append(frame)
            previous_report = capture._reporting
            try:
                with inner:
                    try:
                        yield
                    finally:
                        capture._drain_current()
                        # unittest reports synchronously from inner.__exit__.
                        # The report therefore reads this frame without having
                        # to guess a label or match a variation number.
                        capture._reporting = frame
            finally:
                capture._reporting = previous_report
                capture._frames.pop()
                # unittest may suppress an outer report after a nested subtest
                # fails. Keep its prints on the enclosing scope in that case.
                if not frame.reported:
                    capture._current_chunks().extend(frame.chunks)

        self._subtest = subtest
        unittest.TestCase.subTest = subtest
        config.add_cleanup(self.close)

    def close(self):
        unittest.TestCase.subTest = self._original_subtest

    @contextmanager
    def test(self, item):
        if not isinstance(getattr(item, "instance", None), unittest.TestCase):
            yield
            return

        self._nodeid = item.nodeid
        self._parent_chunks[item.nodeid] = []
        self._stderr = []
        try:
            yield
        finally:
            # This runs inside pytest's capture wrapper, before the buffer is
            # closed, and keeps output after the last subtest on its parent.
            self._drain_current()
            if self._stderr:
                item.add_report_section("call", "stderr", "".join(self._stderr))
            self._nodeid = None

    def _current_chunks(self):
        if self._frames:
            return self._frames[-1].chunks
        return self._parent_chunks[self._nodeid]

    def _drain_current(self):
        if self._manager is not None:
            captured = self._manager.read_global_capture()
            if captured.out:
                self._current_chunks().append(captured.out)
            # Reading global capture consumes both streams. Keep stderr on
            # pytest's call report instead of discarding its diagnostics.
            if captured.err:
                self._stderr.append(captured.err)

    def output_for(self, report):
        if getattr(report, "context", None) is not None:
            if self._reporting is not None:
                self._reporting.reported = True
                return "".join(self._reporting.chunks)
        elif report.nodeid in self._parent_chunks:
            return "".join(self._parent_chunks[report.nodeid])
        return report.capstdout
