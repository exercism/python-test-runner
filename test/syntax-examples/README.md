# Syntax-diagnostic Examples

These files are copied into temporary submissions by `../test_syntax_errors.py`.
They are intentionally named outside pytest's automatic test discovery patterns.
Some contain invalid Python, so edit them as ordinary source files rather than importing them.
The tests check the friendly collection-error path, ownership of source files, and existing reporting for unrelated failures.
