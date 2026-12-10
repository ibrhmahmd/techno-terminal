"""Marker for HTML the code built itself, so template rendering does not escape it."""


class SafeHtml(str):
    """A str of trusted, already-escaped HTML. Everything else is escaped on render."""
