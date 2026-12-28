# Test-source goldens

Each Python file contains a test-source example, and its matching `.txt` file is the expected complete method body.
`test/test_test_code.py` compares the extracted text with that golden, using the same file-comparison idea as the full `results.json` scenarios.
These known source-boundary failures are marked with strict xfail until the runner fix lands.
An unexpected pass fails the suite, so the marker must be removed when extraction is corrected.
The adjacent-method fixture intentionally omits a blank separator to check that the next method is not included in the reported body.
