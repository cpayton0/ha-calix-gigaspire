"""Exceptions raised by pycalix_exos."""

from __future__ import annotations


class CalixError(Exception):
    """Base error for all library failures."""


class CalixConnectionError(CalixError):
    """The gateway could not be reached or timed out."""


class CalixTLSError(CalixConnectionError):
    """The gateway certificate did not match the pinned fingerprint."""


class CalixAuthError(CalixError):
    """Login was rejected (bad credentials, disabled account)."""

    def __init__(
        self,
        message: str,
        *,
        status: str | None = None,
        failures: int | None = None,
        max_failures: int | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.failures = failures
        self.max_failures = max_failures


class CalixLockedOutError(CalixAuthError):
    """The gateway has temporarily blocked logins after repeated failures."""

    def __init__(self, message: str, *, lock_minutes: int | None = None) -> None:
        super().__init__(message, status="locked")
        self.lock_minutes = lock_minutes


class CalixSessionExpiredError(CalixError):
    """The session expired and re-login did not restore it."""


class CalixApiError(CalixError):
    """The gateway returned an EXOS error code such as ``#ERROR_078``."""

    def __init__(self, code: str, endpoint: str) -> None:
        super().__init__(f"{endpoint} returned {code}")
        self.code = code
        self.endpoint = endpoint


class CalixNotSupportedError(CalixApiError):
    """The endpoint is not supported on this model or firmware (``#ERROR_019``)."""


class CalixResponseError(CalixError):
    """The gateway response could not be parsed."""
