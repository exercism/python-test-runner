# Test-source goldens

Each Python file contains an authored test callable, and its matching `.txt` file is the expected complete body.
`test/test_test_code.py` loads the fixture definition without executing its test method and compares inspected source with that golden.
Examples cover multiline statements, conditional branches, cleanup blocks, nested subtests, adjacent methods, aliases, helpers, inherited methods, decorators, multiline signatures, multiline string contents, and single-line definitions.
The adjacent-method and single-line fixtures intentionally retain their unusual layouts.
Initial comments must remain in the body, while function headers and decorators must not appear there.
Source lookup uses callable metadata rather than matching pytest IDs or resolving class bases.
Same-named functions must keep their own source even when one extractor handles both.
Doctest and custom/generated-item source remain separate adapter work.
