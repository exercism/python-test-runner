try:
    from broken import hello
except SyntaxError as error:
    raise RuntimeError("independent collection error") from None
