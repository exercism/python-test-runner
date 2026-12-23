"""Student-facing diagnostics for syntax errors in declared solution files."""
from pathlib import Path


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
