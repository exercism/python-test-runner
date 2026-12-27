import pytest

from solution import hello


@pytest.fixture
def setup_input():
    hello()


@pytest.fixture
def teardown_input():
    yield
    hello()


def test_setup(setup_input):
    pass


def test_teardown(teardown_input):
    pass
