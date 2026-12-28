# Runner tests

## Full-response goldens

Most end-to-end checks use an `example-*` directory containing a solution, its test module, and an expected `results.json`.
Some scenarios also provide `.meta/config.json` and helper files.
The shared driver in `test_runner.py` runs the scenario and compares the complete parsed JSON response with its golden.
JSON layout and object-key order do not matter; fields, values, strings, and result-array order do.
A scenario that intentionally produces a failing or error response is still a passing runner test when it matches the golden.

For examples from the coverage batch, see:

- `example-output-boundaries`: escaped text, omitted empty output, and the 499/500/501-character boundaries.
- `example-failure-then-success`: a later passing test must not clear an overall failure.
- `example-wrapped-syntax-cause` and `example-wrapped-syntax-context`: wrapped syntax errors retain their student-facing diagnostic.
- `example-suppressed-syntax-context`: a suppressed syntax error must not replace the independent collection error.

The `broken.py` files in the syntax scenarios intentionally contain invalid Python.
They are fixture inputs, not modules to import directly or collect as runner tests.
The existing `example-*` exclusion in `pytest.ini` keeps them out of outer test discovery.

## Source-text goldens

Each Python example in `source-examples/` has a matching `.txt` file containing its expected complete method body.
`test_test_code.py` compares the runner's extracted text with that golden.
The five confirmed source-boundary bugs are strict xfails until the separate runner fix is implemented.
An unexpected pass fails CI, prompting removal of the marker with the fix.
The text goldens describe the correct complete source, not the currently truncated output.

## Focused helper checks

A few contracts are clearer without a full runner submission:

- `test_data.py` checks that separate results do not share mutable feature defaults.
- `test_utils.py` checks slug and directory validation, including inputs rejected before a results file can be written.
- `test_error_formatting.py` checks cyclic exception chains and paths outside the solution root directly.

These complement the goldens; the complete-response scenarios already check feature metadata for passing, failing, and error results.
The separate stdout, syntax, and input regression modules also retain their existing focused checks.

## Running the suite

From the repository root, use the production Docker configuration:

```sh
./bin/run-tests-in-docker.sh
```

CI builds the same Dockerfile and runs the shared suite automatically.
No additional packages or plugins are needed for the coverage batch.
