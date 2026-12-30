# Runner Tests

## Full-Response Golden Files ("goldens")

Most end-to-end checks use an `example-*` directory containing a solution, its test module, and an expected `results.json`.
Some scenarios also provide `.meta/config.json` and helper files.
The shared driver in `test_runner.py` runs the exercise scenario and compares the complete parsed JSON response with its golden file.
JSON layout and object-key order do not matter; `fields`, `values`, `strings`, and `result-array` order do.
A scenario that intentionally produces a failing or `error` response is still a passing runner test when it matches the golden file.

For examples from the coverage batch, see:

- `example-output-boundaries`: escaped text, omitted empty output, and the 499/500/501-character boundaries.
- `example-failure-then-success`: a later passing test must not clear an overall failure.
- `example-wrapped-syntax-cause` and `example-wrapped-syntax-context`: wrapped syntax errors retain their student-facing diagnostic.
- `example-suppressed-syntax-context`: a suppressed syntax error must not replace the independent collection error.

The `broken.py` files in the syntax scenarios intentionally contain invalid Python.
They are fixture inputs, not modules to import directly or collect as runner tests.
The existing `example-*` exclusion in `pytest.ini` keeps them out of outer test discovery.

## Runtime Subtest Identity

`example-runtime-subtests` checks `unittest` and `native-pytest` `subtests` that share a label, use labels containing parentheses, or have no message label at all.
The `complete-response` golden keeps each round's outcome and output separate, including a failed round followed by a passing one.
Children inherit their task metadata directly from their parent.
Children's internal identities combine the full parent node ID with a per-parent report sequence; those identities add no fields to the report JSON.
Display labels are taken from the `subtest` context and are not used as dictionary keys.
Parent/child classification also remains independent of label text when formatting `concept-exercise` results.

## Source-Text Goldens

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

## Native pytest Exercise Samples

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

## Parameterized and Class-Based Native Tests

`example-native-parameters` parameterizes Space Age's eight existing planet cases, preserving their exact-equality assertions and example implementation.
A separate, explicitly labeled pass/fail/pass group deliberately uses one wrong expectation to check independent case IDs, outcomes, stdout, and source association.
The cases from one test function share source; the two parameterized functions retain their distinct bodies.
`example-native-classes` adapts all eight Game of Life cases into a native class, preserving every input matrix and expected result.
The empty-matrix method is inherited from an uncollected base class; the zero-neighbor method receives its original matrix from a class-defined fixture.
Content originals are unchanged, and exercise modernization remains separate.

## Collection Order

The runner keeps collected test files in their supplied order, then uses pytest's source locations to order tests within each file.
Parameterized cases sharing a location retain their collected order.
Items without a source line follow located items in their file and retain their collected order.
The `example-source-order` golden checks unittest definition order and the test-file sequence declared in `.meta/config.json`.
Its file and method names deliberately disagree with the intended order.
`test_collection.py` separately checks native pytest and doctest collection using the ordinary files in `collection-examples/`.
Those collection-only checks do not establish complete result-reporting support for those styles.
Existing concept-exercise JSON presentation remains governed by task IDs and names.

## Traceback Flags and JSON

Every full-response golden runs with the normal runner settings.
Four additional comparisons check that `--tb=long` and `--tb long` preserve the complete golden JSON for a failing test and a collection error.
`test_arguments.py` checks the default traceback setting, both flag forms, repeated flags, preservation of unrelated options, and the unchanged caller argument list.
The runner still forces `--tb=no`; choosing another traceback style does not change that policy.
`example-flag-data` checks that literal `--tb=long` and `--tb long` strings remain unchanged as solution inputs, return values, and stdout.
These focused checks replace replaying every scenario under all six traceback styles.

## Maintaining Result Serialization

`runner/data.py` builds a public response explicitly instead of recursively converting every `dataclass` field with `asdict()`.
This avoids traversing and copying internal result data just to produce JSON.
`Test.as_dict()` defines the per-test fields for both ordinary `tests` and `subtests`.
`Results.as_json()` defines the session `fields` and retains display-name formatting and result ordering.
Adding a `dataclass field` alone does not add it to the response.

When a public response field is added or changed:

1. Update `Test.as_dict()` for a `test field`, or the response dictionary in `Results.as_json()` for a `session field`.
2. Define any omission rule **_explicitly_** and preserve existing behavior for other fields.
3. Update the fully populated fixture in `test_public_result_fields_are_included_in_populated_responses` in `test_data.py` so new fields are exercised even if the default would omit it.
4. Update affected full-response goldens for the intended response change and run the focused checks and complete test suite.

The field-coverage check compares the public `dataclass field` names with the emitted keys for a populated `session`, ordinary `test`, and `subtest`.
A new public `field` missing from serialization causes an assertion failure that names the serializer to update.
Internal `fields` use a leading underscore and remain outside that public-field comparison.
Serializers do not emit internal `fields` automatically.
The complete-response goldens protect `field values`, omission behavior, labels, and ordering.
The repeatability check separately protects the original result objects and their list order from in-place formatting or sorting.

For the focused checks, use the production Docker command below with the current image:

```sh
docker run --rm \
  --network none \
  --read-only \
  --mount type=bind,src="${PWD}/test",dst=/opt/test-runner/test \
  --mount type=tmpfs,dst=/tmp \
  --workdir /opt/test-runner \
  --entrypoint pytest \
  exercism/python-test-runner \
  -q test/test_data.py
```

Rebuild the image after changing runner source, as described under Running the Suite.

## Focused Helper Checks

A few contracts are clearer without a full runner submission:

- `test_data.py` checks independent mutable feature defaults, serialization field coverage, and repeatable serialization that leaves result objects unchanged.
- `test_utils.py` checks slug and directory validation, including inputs rejected before a results file can be written.
- `test_error_formatting.py` checks cyclic exception chains and paths outside the solution root directly.

These complement the goldens.
Complete-response scenarios already check feature metadata for `passing`, `failing`, and `error` results.
The separate `stdout`, `syntax`, and `input` regression modules also retain their existing focused checks.

## Walkthrough: Collection Checks

[The collection driver][collection-driver] checks the final collected item order using the real reporter and real pytest items.
It does not execute the collected exercise tests or compare a `results.json` response.
A direct list comparison makes the collection contract visible without introducing a full-response golden with unrelated fields.

The `native-parameters-and-class` case follows this path:

1. The driver creates a temporary directory for `order.json` and selects [the native cases][native-collection-cases].
2. It launches [the collection helper][collection-helper] in a fresh Python subprocess, with the fixture directory as its working directory and the runner root on `PYTHONPATH`.
3. The helper calls pytest with `--collect-only`, the real `ResultsReporter`, and `CollectionRecorder`.
4. The reporter applies its collection ordering.
5. The recorder's hook wrapper resumes after collection modification and writes the final `item.name` list to `order.json`.
6. The driver checks the subprocess exit code and compares that list with the expected names in its parameter table.

The fixture deliberately puts `z` names before `a` names in source order.
Its parameter IDs also put `second` before `first`, and its module-scoped fixture exercises pytest's parameter grouping.
The expected list therefore checks definition order, stable parameter ties, and the reporter's final ordering after fixture grouping.
It is not an alphabetical-sort test.

The other two cases use module docstrings and a text doctest file.
They prove that those real collected item types can pass through the collection logic.
They do not establish doctest execution, per-example reporting, or failure formatting.

If the subprocess assertion fails, its captured `stdout` and `stderr` are included in the failure to show the inner pytest error.
If the name-list assertion fails, compare the lists for missing items, changed IDs, or changed order before editing the expectation.
A passing collection check is not evidence that the collected test bodies pass.

## Walkthrough: Source Checks

[The source driver][source-driver] contains both text-golden comparisons and a direct source-association checks.
These are different from the full-response goldens: the expected artifact is a `method body`, not a full runner response.

[The multiline assertion example][multiline-source], follows this path:

1. The driver finds the Python fixture through its `source-examples/*.py` parameter list.
2. `load_function()` imports that fixture module and retrieves `SourceTest.test_source`.
3. Importing runs the module's imports, class definitions, and decorators; it does not call the test method.
4. A fresh `SourceExtractor` inspects the actual callable and extracts its body.
5. The driver reads [the matching text golden][multiline-golden], removes trailing newline characters, and compares the strings exactly.

The example's multiline assertion must include its closing parenthesis.
The expected text excludes the method header and preserves the body's relative indentation.
Other fixtures protect branches, cleanup blocks, adjacent methods, initial comments, aliases, inherited/decorated callables, signatures, and multiline strings.
The fixture layout is intentional; formatting a single-line or adjacent-method example can remove the condition that it tests.

The separate `test_same_named_callables_keep_their_own_source_in_one_run` check sends functions from different fixtures through one extractor.
Their function names are identical, but their bodies differ.
This catches source caches or lookup rules that confuse same-named callables; it is not a cache-performance benchmark.

If a text comparison fails, inspect the returned source and the `.py`/`.txt` pair together.
An empty result can indicate unavailable source or a parsing/inspection problem; a truncated or wrong body points to boundaries or callable association.
This check **does not execute the body's assertions**, so it cannot establish the exercise solution's correctness.
Only change the text golden when the intended reported body has changed, rather than recording whatever a broken extractor returned.

## Running the Suite

From the repository root, use the production Docker configuration:

```sh
./bin/run-tests-in-docker.sh
```

### Running Collection and Source Checks

To run `test_collection.py` and `test_test_code.py` without the full suite, use the commands below.

Build the image from the repository root if it is not already current:

```sh
docker build -t exercism/python-test-runner .
```

Then run the two drivers in the production image:

```sh
docker run --rm \
  --network none \
  --read-only \
  --mount type=bind,src="${PWD}/test",dst=/opt/test-runner/test \
  --mount type=tmpfs,dst=/tmp \
  --workdir /opt/test-runner \
  --entrypoint pytest \
  exercism/python-test-runner \
  -q test/test_collection.py test/test_test_code.py
```

Keep the same writable test-directory mount used by the shared suite; the container root remains read-only.
To run one group, keep only its driver path at the end of the command.
To narrow things further, append `-k multiline_assertion` for that single source example or `-k module-doctests` for that specific collection case.
These checks use the production plugin settings without enabling extra fixtures or installing additional packages.

CI builds the same Dockerfile and runs the shared suite automatically.
No additional packages or plugins are needed for coverage.

[collection-driver]: test_collection.py
[collection-helper]: collection-examples/check_collection.py
[multiline-golden]: source-examples/multiline_assertion.txt
[multiline-source]: source-examples/multiline_assertion.py
[native-collection-cases]: collection-examples/native_cases.py
[source-driver]: test_test_code.py
