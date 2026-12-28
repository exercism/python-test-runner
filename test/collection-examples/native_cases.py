import pytest


@pytest.mark.parametrize("value", [2, 1], ids=["second", "first"])
def test_z_first(value):
    assert value > 0


class TestNative:
    def test_z_second(self):
        assert True

    def test_a_third(self):
        assert True


@pytest.fixture(scope="module", params=["second", "first"])
def shared_value(request):
    return request.param


def test_z_shared(shared_value):
    assert shared_value


def test_a_shared(shared_value):
    assert shared_value
