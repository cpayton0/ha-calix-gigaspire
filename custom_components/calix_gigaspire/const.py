"""Constants for the Calix GigaSpire integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "calix_gigaspire"

CONF_FINGERPRINT: Final = "fingerprint"
CONF_TRACK_CLIENTS: Final = "track_clients"
CONF_SCAN_INTERVAL: Final = "scan_interval"

DEFAULT_SCAN_INTERVAL: Final = 60
MIN_SCAN_INTERVAL: Final = 30
MAX_SCAN_INTERVAL: Final = 600
DEFAULT_TRACK_CLIENTS: Final = False

# Boot and connect timestamps derived from uptime drift by a second or two per poll.
TIMESTAMP_TOLERANCE: Final = timedelta(minutes=2)

MANUFACTURER: Final = "Calix"
