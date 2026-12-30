"""Check serialization and object contracts that full-response goldens cannot observe."""
from copy import deepcopy
from dataclasses import fields
from json import loads

from runner.data import Results, Status, Subtest, Test as ResultTest


def test_feature_defaults_are_independent_between_results():
    first, second = Results(), Results()
    first.features["tests"].append("future_feature")
    assert second.features == {"tests": ["results_per_test", "task_ids"]}


def test_serialization_is_repeatable_without_changing_results():
    parent = ResultTest(
        name="ExampleTest.test_second", task_id=2,
        test_code="assert result", output="printed output",
    )
    child = Subtest(
        name="ExampleTest.test_first [variation #1]", task_id=1,
        status=Status.FAIL, message="a failed variation",
    )
    results = Results(status=Status.FAIL, tests=[parent, child])
    original_tests = results.tests
    before = deepcopy(results)

    serialized = results.as_json()

    assert results.as_json() == serialized
    assert results == before
    assert results.tests is original_tests
    assert results.tests[0] is parent
    assert results.tests[1] is child


def test_public_result_fields_are_included_in_populated_responses():
    for result_type in (ResultTest, Subtest):
        test = result_type(
            name="ExampleTest.test_case", message="test diagnostic",
            test_code="assert result", task_id=1, output="printed output",
        )
        results = Results(message="session diagnostic", tests=[test])
        payload = loads(results.as_json())

        assert set(payload) == {
            field.name for field in fields(Results) if not field.name.startswith("_")
        }, "Update Results.as_json() and this populated fixture for new public fields"
        assert set(payload["tests"][0]) == {
            field.name for field in fields(result_type) if not field.name.startswith("_")
        }, "Update Test.as_dict() and this populated fixture for new public fields"
