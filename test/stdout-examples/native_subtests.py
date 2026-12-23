def test_native(subtests):
    print("parent")
    with subtests.test("variation #1"):
        print("native child")
        assert False
    print("after")
