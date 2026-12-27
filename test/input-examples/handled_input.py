def hello():
    try:
        return input("What is your name? ")
    except OSError:
        return "Hello, World!"
