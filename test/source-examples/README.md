# Test-source goldens

Each Python file contains a test-source example, and its matching `.txt` file is the expected complete method body.
`test/test_test_code.py` compares the extracted text with that golden, using the same file-comparison idea as the full `results.json` scenarios.
The examples cover multiline assertions, conditional branches, cleanup blocks, nested subtests, and adjacent methods.
The adjacent-method fixture intentionally omits a blank separator to check that the next method is not included in the reported body.
