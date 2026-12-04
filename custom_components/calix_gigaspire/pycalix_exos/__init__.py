"""Unofficial async client for the local web API of Calix EXOS (GigaSpire) gateways."""

from .client import CalixClient, GatewayData, fetch_certificate_fingerprint
from .exceptions import (
    CalixApiError,
    CalixAuthError,
    CalixConnectionError,
    CalixError,
    CalixLockedOutError,
    CalixNotSupportedError,
    CalixResponseError,
    CalixSessionExpiredError,
    CalixTLSError,
)

__all__ = [
    "CalixApiError",
    "CalixAuthError",
    "CalixClient",
    "CalixConnectionError",
    "CalixError",
    "CalixLockedOutError",
    "CalixNotSupportedError",
    "CalixResponseError",
    "CalixSessionExpiredError",
    "CalixTLSError",
    "GatewayData",
    "fetch_certificate_fingerprint",
]
