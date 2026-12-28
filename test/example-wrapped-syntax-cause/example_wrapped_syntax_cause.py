try:
    from broken import hello
except SyntaxError as error:
    raise RuntimeError("wrapped syntax error") from error
