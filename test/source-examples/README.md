# Test-source goldens

Each Python file contains a test-source example, and its matching `.txt` file is the expected complete method body.
`test/test_test_code.py` compares the extracted text with that golden, using the same file-comparison idea as the full `results.json` scenarios.
The examples cover multiline assertions, conditional branches, cleanup blocks, nested subtests, and adjacent methods.
The `adjacent-method` fixture intentionally omits a blank separator to check that the next method is not included in the reported body.

`Class-shape` examples cover directly imported `TestCase` aliases, `unittest` module aliases, helper classes before and after tests, and an indirect `TestCase` base.
Helper methods deliberately share test-method names to check that source keys retain their class scope.

The lexical source index is an interim strategy, not a general resolver for `pytest` node IDs.
Before supporting inherited methods, wrapped/decorated callables, parameterized IDs, generated tests, or doctests, review the extraction strategy using collected-item/source metadata and test-style-specific handling.
Do not assume those runtime test identities map directly to `AST` definition paths.
