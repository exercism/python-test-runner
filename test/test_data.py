"""Check object isolation that separate runner-process goldens cannot observe."""
from runner.data import Results


def test_feature_defaults_are_independent_between_results():
    first, second = Results(), Results()
    first.features["tests"].append("future_feature")
    assert second.features == {"tests": ["results_per_test", "task_ids"]}
