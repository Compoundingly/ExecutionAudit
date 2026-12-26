"""The two ways an import can stop. Both carry a code for programs and a sentence for people."""


class ImportStopped(Exception):
    """The file cannot be used. Nothing from it reaches a result."""

    kind = "stopped"

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def as_dict(self):
        return {"kind": self.kind, "code": self.code, "message": self.message, "details": self.details}


class Question(ImportStopped):
    """The import stopped at something only the user can decide."""

    kind = "question"
