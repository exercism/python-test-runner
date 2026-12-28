from example_native_output_pass import echo


def test_plain_output():
    assert echo("ordinary passing output") == "ordinary passing output"


def test_passing_subtests(subtests):
    print("before")
    with subtests.test("variation #1"):
        assert echo("first child") == "first child"
    print("between")
    with subtests.test("variation #2"):
        assert echo("second child") == "second child"
    print("after")
