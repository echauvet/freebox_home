"""Errors of the Freebox OS client.

Every refusal by the box carries its ``error_code`` (``invalid_token``,
``insufficient_rights``, ``nodev``...). An answer that is not JSON (the box
restarting, a proxy page) is not one of them: it raises
``aiohttp.ClientResponseError``, like no answer at all.
"""

from __future__ import annotations


class FreeboxError(Exception):
    """The box refused a request (see ``error_code``)."""

    def __init__(self, message: str, error_code: str | None = None) -> None:
        """Message for the logs; ``error_code`` as sent by the box, if any."""
        super().__init__(f"{message} ({error_code})" if error_code else message)
        self.error_code = error_code


class HttpRequestError(FreeboxError):
    """An API request was refused."""


class InsufficientPermissionsError(HttpRequestError):
    """The application lacks the permission (granted in Freebox OS)."""


class AuthorizationError(FreeboxError):
    """Login or application authorization refused."""


class AppTokenMissingError(AuthorizationError):
    """No usable application token, and requesting one was not allowed."""


class InvalidTokenError(FreeboxError):
    """The application descriptor is incomplete."""


class NotOpenError(FreeboxError):
    """The client is used before ``open()`` or after ``close()``."""
