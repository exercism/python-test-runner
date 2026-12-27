# Interactive input examples

These ordinary Python files are copied into temporary submissions by `test/test_input_errors.py`.
They cover blocked reads during imports, function calls, setup, teardown, and unittest and pytest subtests.
They also check that unrelated exceptions, test-owned reads, caught errors, and supplied input keep their existing behavior.
The tests assert diagnostic messages, statuses, and output ownership directly, without recording unrelated traceback text in full-result snapshots.
They complement the existing golden-file tests.
CI discovers `test/test_input_errors.py` as part of the full runner test suite.
