from solution import hello


def test_hello():
    input("A prompt in the exercise tests: ")
    assert hello() == "Hello, World!"
