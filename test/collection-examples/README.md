# Collection examples

These ordinary pytest and doctest files exercise collection without requiring complete result reporting for those styles.
`test_collection.py` invokes the real reporter with `--collect-only` in a separate process and compares the final item names.
The recorder uses a hook wrapper to observe the completed ordering step.
Parameterized cases share one source location and must retain their collected order.
Module-scoped fixture parameters exercise pytest's fixture grouping, which runs before the reporter's final source-order policy.
The doctest functions deliberately oppose alphabetical order, while the text file has no Python test-function definition.
The full-response source-order scenario separately checks unittest execution and JSON result order across configured test files.
