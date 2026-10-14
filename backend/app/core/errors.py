class InputError(ValueError):
    """Invalid or unsupported repository input."""


class MissingError(LookupError):
    """Resource not registered."""
