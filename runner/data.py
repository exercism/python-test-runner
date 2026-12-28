"""
Datatypes to support the Python test runner.
"""
from dataclasses import dataclass, field, asdict
from enum import Enum, auto
from json import JSONEncoder, dumps
from typing import Any, List, NewType, Optional
from pathlib import Path
from re import compile, match, sub

# an exercise slug, ie two-fer
Slug = NewType("Slug", str)

# a directory
Directory = NewType("Directory", Path)

# a Pytest-style hierarchy, ./file.py::Class::test_function
Hierarchy = NewType("Hierarchy", str)


class Status(Enum):
    """
    The status of a given test or test session.
    """

    PASS = auto()
    FAIL = auto()
    ERROR = auto()


# a (optional) message for inclusion in results.json
Message = Optional[str]
Output = Optional[str]


@dataclass
class SourceRange:
    """One-based definition and final-source line numbers."""

    lineno: int
    end_lineno: int


@dataclass
class _SubtestOutput:
    chunks: list[str] = field(default_factory=list)
    reported: bool = False


@dataclass
class Test:
    """
    An individual test's results.
    """

    name: str
    status: Status = Status.PASS
    message: Message = None
    test_code: str = ""
    task_id: int = 0

    # for an explanation of why both of these are necessary see
    # https://florimond.dev/blog/articles/2018/10/reconciling-dataclasses-and-properties-in-python/
    output: Output = None
    _output: Output = field(default=None, init=False, repr=False)

    def _update(self, status: Status, message: Message = None) -> None:
        self.status = status

        if message:
            self.message = message

    @property
    def output(self) -> Output:
        return self._output

    @output.setter
    def output(self, captured: Output) -> None:

        # this test is necessary due to a curious artifact of @dataclass when
        # combined with @property; if no value is passed to the Test constructor
        # then the generated __init__ will attempt to call the property.setter
        # with the property itself; by ignoring that we let the private field's 
        # default value (in this case None) remain in place
        if isinstance(captured, property):
            return

        captured = captured.strip()

        truncate_msg = " [Output was truncated. Please limit to 500 chars]"
        if len(captured) > 500:
            captured = captured[: 500 - len(truncate_msg)] + truncate_msg
        self._output = captured

    def fail(self, message: Message = None) -> None:
        """
        Indicate this test failed.
        """
        self._update(Status.FAIL, message)

    def error(self, message: Message = None) -> None:
        """
        Indicate this test encountered an error.
        """
        self._update(Status.ERROR, message)


    def is_passing(self):
        """
        Check if the test is currently passing.
        """
        return self.status is Status.PASS


@dataclass
class Subtest(Test):
    """A runtime child result with the same JSON fields as an ordinary test."""


@dataclass
class Results:
    """
    Overall results of a test run.
    """

    features: dict[str, list[str]] = field(
        default_factory=lambda:  { "tests": ["results_per_test", "task_ids"] }
    )
    status: Status = Status.PASS
    message: Message = None
    tests: List[Test] = field(default_factory=list)

    def add(self, test: Test) -> None:
        """
        Add a Test to the list of tests.
        """
        if test.status is Status.FAIL:
            self.fail()

        self.tests.append(test)

    def fail(self) -> None:
        """
        Indicate the test run had at least one failure.
        """
        self.status = Status.FAIL

    def error(self, message: Message = None) -> None:
        """
        Indicate the test run fatally errored.
        """
        self.status = Status.ERROR
        self.message = message

    @staticmethod
    def _factory(items):
        result = {}
        for key, value in items:
            if key == "_output" or key in {"message", "output", "subtest"} and value in (None, "", " "):
                continue

            if isinstance(value, Status):
                value = value.name.lower()

            result[key] = value
        return result

    def as_json(self):
        """
        -  Trim off the TestClass name and test_ prefix from each test_name.
        - Replace underscores with spaces for more human-readable strings.
        - Add a sort order signifier (~) to parent tests with subtests.
         (~) ensures parent tests sort to last position.

        - If it is a concept exercise, sort the current tests array by
          task_id and variation# then Dump all results to formatted JSON.
        """


        trim_name = compile(r'^(.+)(Test\.test_)')
        results = asdict(self, dict_factory=self._factory)
        concept_exercise = False

        for test, item in zip(self.tests, results["tests"]):

            if not isinstance(test, Subtest) and item["task_id"] > 0:
                item["name"] = sub(trim_name, '\\1 > ', item["name"]).replace('_', ' ') + "~"
                concept_exercise = True
            else:
                item["name"] = sub(trim_name, '\\1 > ', item["name"]).replace('_', ' ')

        if concept_exercise:
          results["tests"] = sorted(results["tests"], key= lambda item: (item["task_id"], item["name"]))
        else:
          results["tests"] = sorted(results["tests"], key=lambda item: (item["task_id"]))

        return dumps(results, indent=2)
