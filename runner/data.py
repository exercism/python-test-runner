"""
Datatypes to support the Python test runner.
"""
from dataclasses import dataclass, field
from enum import Enum, auto
from json import JSONEncoder, dumps
from typing import Any, List, NewType, Optional
from pathlib import Path
from re import compile, match, sub

# an exercise slug, ie two-fer
Slug = NewType("Slug", str)

# a directory
Directory = NewType("Directory", Path)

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


    def as_dict(self):
        """Build a fresh response dictionary without recursively copying the dataclass.

        New public Test/Subtest fields must be added here deliberately, including
        any omission rule. Update the populated-response check in test_data.py.
        """
        result = {"name": self.name, "status": self.status.name.lower()}
        if self.message not in (None, "", " "):
            result["message"] = self.message
        result["test_code"] = self.test_code
        result["task_id"] = self.task_id
        if self.output not in (None, "", " "):
            result["output"] = self.output
        return result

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
        # New public Results fields belong here; Test/Subtest fields go in
        # Test.as_dict(). Update test_data.py and the affected response goldens.
        # Explicit dictionaries avoid asdict() traversing/copying internal data.
        results = {
            "features": self.features,
            "status": self.status.name.lower(),
        }
        if self.message not in (None, "", " "):
            results["message"] = self.message
        results["tests"] = [test.as_dict() for test in self.tests]
        concept_exercise = False

        for test, item in zip(self.tests, results["tests"], strict=True):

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
