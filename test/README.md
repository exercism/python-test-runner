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
`test_test_code.py` loads the authored fixture callable and compares extracted text with that golden.
`runner/source.py` reads the callable pytest collected, rather than interpreting its node ID as an AST path.
The extractor unwraps decorated callables with standard inspection metadata and caches source per callable for one reporter run.
A small `AST`/`token` pass identifies the actual function body, preserving initial comments and supporting multiline signatures and single-line definitions.

Unavailable callable source produces an empty `test_code`; it does not prevent pytest from executing the test.
The runner's dataclasses, including source ranges and capture frames, remain in `runner/data.py`.
The goldens cover complete statements, trailing branches, nested subtests, adjacent definitions, aliases, inherited methods, decorated methods, and signature shapes.
A separate check exercises same-named functions with different bodies through one extractor instance.
Doctest and custom/generated-item source require their own adapters; this function adapter does not infer test origin or rewrite submitted source.

## Native pytest exercise samples

The `example-native-*` directories contain copies of five practice and three concept exercise examples and tests.
The source content snapshot is commit `1129af20f14134752dd4f2da8480e34617641e88` of `exercism/python`.
The content repository originals are unchanged.

| Exercise | Main coverage |
| --- | --- |
| Leap | Boolean identity assertions |
| Binary Search | Normal results and exception checks |
| Robot Simulator | Stateful objects |
| Micro Blog | Unicode string values |
| Linked List | Operation sequences and exceptions |
| Meltdown Mitigation | Labeled native subtests and task IDs |
| Cater Waiter | Module-scoped data fixture, support modules, and labeled subtests |
| Ellen's Alien Game | Objects, multiline assertions, and subtests |

The native copies replace unittest assertions with equivalent native assertions, `assertRaises` with `pytest.raises`, and `subTest` with the `subtests` fixture.
Cater Waiter's module-scoped `recipe_data` fixture supplies its existing data module, preserving generator consumption and shared module-data semantics.
Conversion validation compared 242 passing result rows with the copied unittest versions, matching normalized labels, outcomes, task IDs, and stdout.
Source text and native display names are reviewed in their own complete-response goldens.
`example-native-meltdown-failure` reuses the Meltdown tests with a deliberately faulty copied solution: the first efficiency round fails, later rounds pass, each prints its call number, and the parent remains failed.
`example-native-output-pass` protects stdout from an ordinary passing function and an all-passing native subtest group, including parent output before, between, and after children.
The parameterized and class-based scenarios below extend this first sample; coverage remains representative rather than exhaustive for every plugin or runtime-generated test.

## Parameterized and class-based native tests

`example-native-parameters` parameterizes Space Age's eight existing planet cases, preserving their exact-equality assertions and example implementation.
A separate, explicitly labeled pass/fail/pass group deliberately uses one wrong expectation to check independent case IDs, outcomes, stdout, and source association.
The cases from one test function share source; the two parameterized functions retain their distinct bodies.
`example-native-classes` adapts all eight Game of Life cases into a native class, preserving every input matrix and expected result.
The empty-matrix method is inherited from an uncollected base class; the zero-neighbor method receives its original matrix from a class-defined fixture.
Content originals are unchanged, and exercise modernization remains separate.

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
