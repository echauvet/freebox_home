"""Freebox OS API client, built into the integration (no Home Assistant code).

The Freebox API is handled directly by this code: since 3.4.0 the integration
no longer depends on the ``freebox-api`` library (PyPI), and nothing else is
installed with it. Only the calls the integration uses are here, each one
tested against a fake box (see README.md in this folder).
"""

from .client import FreeboxClient, create_ssl_context
from .errors import (
    AppTokenMissingError,
    AuthorizationError,
    FreeboxError,
    HttpRequestError,
    InsufficientPermissionsError,
    InvalidTokenError,
    NotOpenError,
)

__all__ = [
    "AppTokenMissingError",
    "AuthorizationError",
    "FreeboxClient",
    "FreeboxError",
    "HttpRequestError",
    "InsufficientPermissionsError",
    "InvalidTokenError",
    "NotOpenError",
    "create_ssl_context",
]
