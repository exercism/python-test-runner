# Stdout Regression Examples

These are executable examples for `../test_stdout.py`, not golden tests.
The harness copies a selected file into an isolated temporary solution and checks its `results.json` directly.
Edit these files as ordinary Python code - there is no embedded source string to escape.


The filenames deliberately do not match pytest's automatic test discovery
patterns.
`check_session_cleanup.py` is a subprocess helper for checking that two pytest sessions restore `unittest.TestCase.subTest` and retain stderr.
