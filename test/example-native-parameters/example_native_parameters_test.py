import pytest

from space_age import SpaceAge


# Original content cases retain their exact-equality contract.
@pytest.mark.parametrize(
    "seconds, planet, expected",
    [
        (1000000000, "earth", 31.69),
        (2134835688, "mercury", 280.88),
        (189839836, "venus", 9.78),
        (2129871239, "mars", 35.88),
        (901876382, "jupiter", 2.41),
        (2000000000, "saturn", 2.15),
        (1210123456, "uranus", 0.46),
        (1821023456, "neptune", 0.35),
    ],
    ids=["earth", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune"],
)
def test_age(seconds, planet, expected):
    actual = getattr(SpaceAge(seconds), f"on_{planet}")()
    print(f"{planet}: {actual}")
    assert actual == expected


# A wrong expectation is intentional: later parameter cases must still pass.
@pytest.mark.parametrize(
    "seconds, planet, expected",
    [
        (1000000000, "earth", 31.69),
        (2134835688, "mercury", -1.0),
        (189839836, "venus", 9.78),
    ],
    ids=["earth-pass", "mercury-deliberate-failure", "venus-pass"],
)
def test_independent_outcomes(seconds, planet, expected):
    actual = getattr(SpaceAge(seconds), f"on_{planet}")()
    print(f"controlled {planet}: {actual}")
    assert actual == expected
