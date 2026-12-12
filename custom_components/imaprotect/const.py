"""Constants for the IMA Protect integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "imaprotect"
PLATFORMS: list[Platform] = [Platform.ALARM_CONTROL_PANEL]

BASE_URL = "https://www.imaprotect.com"
LOGIN_PATH = "/fr/client/login"
MANAGEMENT_URL = f"{BASE_URL}/fr/client/management"
STATUS_URL = f"{BASE_URL}/fr/client/management/status"
CONTRACT_URL = f"{BASE_URL}/fr/client/contract?hardRefresh=false"

CONF_COOKIES = "cookies"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_SCAN_INTERVAL = 180  # seconds (3 minutes)
MIN_SCAN_INTERVAL = 60
MAX_SCAN_INTERVAL = 3600

STATUS_OFF = "off"
STATUS_PARTIAL = "partial"
STATUS_ON = "on"

VALID_STATUSES = {STATUS_OFF, STATUS_PARTIAL, STATUS_ON}

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)
