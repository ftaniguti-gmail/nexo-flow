"""Domain exceptions for the IAM bounded context."""


class EmailAlreadyRegisteredError(Exception):
    """Raised when registering an email that already exists."""


class InvalidCredentialsError(Exception):
    """Raised when supplied credentials are invalid."""


class InsufficientPermissionsError(Exception):
    """Raised when the authenticated role lacks permission for an action."""


class InvalidTokenError(Exception):
    """Raised when a JWT access token is malformed, tampered, or expired."""


class WeakPasswordError(Exception):
    """Raised when a password does not meet minimum security requirements."""
