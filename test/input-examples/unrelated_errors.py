def hello(kind):
    if kind == "os":
        raise OSError(
            "pytest: reading from stdin while output is captured!  Consider using `-s`."
        )
    raise EOFError("EOF when reading a file")
