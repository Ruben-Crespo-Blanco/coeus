"""Errors."""


class DomainError(Exception):
    """An expected, safe-to-display application error."""

    def __init__(self, message: str, status: int = 400, *, recovery=None):
        super().__init__(message)
        self.status = status
        self.recovery = recovery


class ContentValidationError(DomainError):
    """Repairable content errors with precise paths, without echoing private text."""

    def __init__(self, issues, message=None):
        self.issues = issues
        detail = issues[0].get("message", "") if issues else ""
        super().__init__(
            message
            or f"Generated content failed validation. {detail} See the generation diagnostics.",
            502,
            recovery="content",
        )
