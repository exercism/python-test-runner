class StudentSyntaxError(SyntaxError):
    def __init__(self):
        super().__init__("student-defined error", (__file__, 1, 1, "example"))


raise StudentSyntaxError()
