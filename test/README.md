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

## Runtime subtest identity

`example-runtime-subtests` checks `unittest` and `native-pytest` `subtests` that share a label, use labels containing parentheses, or have no message label at all.
The `complete-response` golden keeps each round's outcome and output separate, including a failed round followed by a passing one.
Children inherit their task metadata directly from their parent.
Children's internal identities combine the full parent node ID with a per-parent report sequence; those identities add no fields to the report JSON.
Display labels are taken from the `subtest` context and are not used as dictionary keys.
Parent/child classification also remains independent of label text when formatting `concept-exercise` results.

## Source-text goldens

Each Python example in `source-examples/` has a matching `.txt` file containing its expected complete method body.
`test_test_code.py` compares the runner's extracted text with that golden.

`runner/source.py` owns extraction and its cache.
`runner/sort.py` orders pytest items using their collected metadata.
The runner's `dataclasses`, including source ranges and capture frames, live in `runner/data.py`.

These regression tests cover multiline assertions, conditional branches, cleanup blocks, nested subtests, and adjacent methods.
The text goldens require the complete method body without including the following method.
Class-shape examples also cover TestCase aliases, module aliases, helper classes, and indirect bases.
`example-source-class-aliases` verifies full-response reporting for aliased unittest classes alongside non-test helpers with matching method names.
The extractor tracks lexical class scope without resolving base classes; this does not add inherited-method, parameterized-ID, or doctest source support.

The lexical source index is an interim strategy, not a general resolver for pytest node IDs.
Before supporting inherited methods, wrapped/decorated callables, parameterized IDs, generated tests, or doctests, review the extraction strategy using collected-item/source metadata and test-style-specific handling.
Do not assume those runtime test identities map directly to AST definition paths.

## Collection order

The runner keeps collected test files in their supplied order, then uses pytest's source locations to order tests within each file.
Parameterized cases sharing a location retain their collected order.
Items without a source line follow located items in their file and retain their collected order.
The `example-source-order` golden checks unittest definition order and the test-file sequence declared in `.meta/config.json`.
Its file and method names deliberately disagree with the intended order.
`test_collection.py` separately checks native pytest and doctest collection using the ordinary files in `collection-examples/`.
Those collection-only checks do not establish complete result-reporting support for those styles.
Existing concept-exercise JSON presentation remains governed by task IDs and names.

## Traceback flags and JSON

Every full-response golden runs with the normal runner settings.
Four additional comparisons check that `--tb=long` and `--tb long` preserve the complete golden JSON for a failing test and a collection error.
`test_arguments.py` checks the default traceback setting, both flag forms, repeated flags, preservation of unrelated options, and the unchanged caller argument list.
The runner still forces `--tb=no`; choosing another traceback style does not change that policy.
`example-flag-data` checks that literal `--tb=long` and `--tb long` strings remain unchanged as solution inputs, return values, and stdout.
These focused checks replace replaying every scenario under all six traceback styles.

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
