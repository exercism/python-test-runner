"""Student-facing diagnostics and failure messages for test results."""
import os
import re
from pathlib import Path
from textwrap import dedent


def format_solution_syntax_error(exception, solution_dir, solution_files):
    """Use Python's own syntax diagnostic, scoped to submitted solution files.

    Collection errors wrap the original exception. Follow that chain rather
    than parsing pytest's rendered traceback. An unrelated error, or one in
    the exercise's tests or dependencies, keeps the existing reporting path.
    """
    seen = set()
    while exception is not None and id(exception) not in seen:
        seen.add(id(exception))
        if (type(exception) in (SyntaxError, IndentationError, TabError)
                and isinstance(exception.filename, str) and exception.filename):
            root = Path(solution_dir).resolve()
            filename = Path(exception.filename).resolve()
            allowed = {(root / name).resolve() for name in solution_files}
            if filename.is_relative_to(root) and filename in allowed:
                from traceback import format_exception_only

                # Reconstruct the diagnostic with a submission-relative name.
                # Python retains responsibility for Unicode, tabs and carets.
                details = (
                    filename.relative_to(root).as_posix(),
                    exception.lineno,
                    exception.offset,
                    exception.text,
                    exception.end_lineno,
                    exception.end_offset,
                )
                diagnostic = type(exception)(exception.msg, details)
                formatted = "".join(format_exception_only(type(diagnostic), diagnostic))
                return (
                    "Python couldn't read your solution, so the tests haven't run yet."
                    "\n\n" + formatted.rstrip()
                )
        exception = exception.__cause__ or (
            None if exception.__suppress_context__ else exception.__context__
        )
    return None


def format_solution_input_error(exception, solution_dir, solution_files):
    """Recognize pytest's blocked stdin read without matching exception text.

    Only a read reached from a declared solution file gets the explanation.
    Other OSErrors, including ones with identical text, keep their diagnostics.
    """
    if type(exception) is not OSError:
        return None

    from _pytest.capture import DontReadFromInput

    traceback = exception.__traceback__
    if traceback is None:
        return None
    root = Path(solution_dir).resolve()
    allowed = {(root / name).resolve() for name in solution_files}
    in_solution = False
    blocked_read = False
    while traceback is not None:
        code = traceback.tb_frame.f_code
        filename = Path(code.co_filename).resolve()
        if filename.is_relative_to(root) and filename in allowed:
            in_solution = True
        if traceback.tb_next is None:
            blocked_read = code in (
                DontReadFromInput.read.__code__, DontReadFromInput.readlines.__code__,
            )
        traceback = traceback.tb_next

    if in_solution and blocked_read:
        return (
            "Your code tried to read interactive input, but Exercism's online tests "
            "can't provide that functionality. "
            "The tests pass values to your functions as arguments. "
            "Use those arguments and return the result instead."
        )
    return None


def format_exception_message(excinfo, node_name):
    """Select and format the traceback for an exception reported by pytest."""
    err = excinfo.getrepr(style="no", abspath=False)

    # Trim off full traceback for first two exercises to be friendlier and clearer.
    if ('lasagna' in node_name or 'hello_world' in node_name) and 'ImportError' in str(err.chain[0]):
        trace = err.chain[-2][0]
    else:
        trace = err.chain[-1][0]

    crash = err.chain[0][1]
    return format_traceback_message(trace, crash)


def format_traceback_message(trace, crash=None):
    """Remove pytest formatting and runner paths from a traceback message."""
    # stringify the traceback, strip pytest-specific formatting
    message = dedent(re.sub("^E |_pytest.nodes.Collector.CollectError: ", "  ", str(trace), flags=re.M))

    # if a path exists that's relative to the runner we can strip it out
    if crash:
        common = os.path.commonpath([Path.cwd(), Path(crash.path)])
        message = message.replace(common, ".")
    return message
