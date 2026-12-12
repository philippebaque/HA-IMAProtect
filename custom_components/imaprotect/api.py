"""Async API client for the IMA Protect web portal."""

from __future__ import annotations

import asyncio
from http.cookies import SimpleCookie
import json
import logging
import re
from typing import Any

import aiohttp

from .const import (
    CONTRACT_URL,
    LOGIN_PATH,
    MANAGEMENT_URL,
    STATUS_URL,
    USER_AGENT,
    VALID_STATUSES,
)

_LOGGER = logging.getLogger(__name__)

_ALARM_TOKEN_RE = re.compile(
    r'<alarm-status\b[^>]*\btoken=["\']([^"\']+)["\']',
    re.IGNORECASE,
)


class ImaProtectError(Exception):
    """Base exception for IMA Protect errors."""


class ImaProtectAuthError(ImaProtectError):
    """Raised when the session cookies are invalid or expired."""


class ImaProtectApiError(ImaProtectError):
    """Raised when the IMA Protect API fails unexpectedly."""


def parse_cookie_string(raw_cookies: str) -> dict[str, str]:
    """Parse a raw Cookie header string (or JSON object) into a dict."""
    cleaned = raw_cookies.strip()
    if not cleaned:
        return {}

    if (
        len(cleaned) >= 2
        and cleaned[0] == cleaned[-1]
        and cleaned[0] in ('"', "'")
    ):
        cleaned = cleaned[1:-1].strip()

    if cleaned.lower().startswith("cookie:"):
        cleaned = cleaned[7:].strip()

    if (
        len(cleaned) >= 2
        and cleaned[0] == cleaned[-1]
        and cleaned[0] in ('"', "'")
    ):
        cleaned = cleaned[1:-1].strip()

    if cleaned.startswith("{"):
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return {str(k).strip(): str(v).strip() for k, v in data.items() if k}
        except json.JSONDecodeError:
            pass

    cookies: dict[str, str] = {}
    for part in cleaned.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, value = part.split("=", 1)
        name = name.strip()
        if name:
            cookies[name] = value.strip()
    return cookies


def format_cookie_header(cookies: dict[str, str]) -> str:
    """Serialize a cookie dict into an HTTP Cookie header value."""
    return "; ".join(f"{name}={value}" for name, value in cookies.items())


class ImaProtectApiClient:
    """Asynchronous client interacting with www.imaprotect.com/fr/client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        raw_cookies: str,
        timeout: int = 20,
    ) -> None:
        """Initialize the API client with an aiohttp session and cookie string."""
        self._session = session
        self._cookies: dict[str, str] = parse_cookie_string(raw_cookies)
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    @property
    def cookies(self) -> dict[str, str]:
        """Return a copy of the active cookie dictionary."""
        return dict(self._cookies)

    @property
    def cookies_header(self) -> str:
        """Return the serialized Cookie header string."""
        return format_cookie_header(self._cookies)

    def update_cookies(self, raw_cookies: str) -> None:
        """Replace the current cookies from a raw cookie string."""
        self._cookies = parse_cookie_string(raw_cookies)

    def _base_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        """Build browser-compatible HTTP headers including active cookies."""
        headers = {
            "Accept": "*/*",
            "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": "https://www.imaprotect.com",
            "Referer": MANAGEMENT_URL,
            "User-Agent": USER_AGENT,
        }
        if self._cookies:
            headers["Cookie"] = self.cookies_header
        if extra:
            headers.update(extra)
        return headers

    def _absorb_set_cookies(self, resp: aiohttp.ClientResponse) -> None:
        """Update internal cookies from Set-Cookie headers returned by the server."""
        raw_headers = resp.headers.getall("Set-Cookie", [])
        if not raw_headers:
            return

        parsed = SimpleCookie()
        for header_val in raw_headers:
            parsed.load(header_val)

        for name, morsel in parsed.items():
            max_age = morsel.get("max-age")
            if max_age == "0" or morsel.value == "deleted":
                self._cookies.pop(name, None)
            elif morsel.value:
                self._cookies[name] = morsel.value

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[int, str, str]:
        """Execute an HTTP request and handle auth redirects and WAF responses."""
        if not self._cookies:
            raise ImaProtectAuthError("No session cookies configured")

        headers = self._base_headers(extra_headers)
        try:
            async with self._session.request(
                method,
                url,
                headers=headers,
                json=json_body,
                timeout=self._timeout,
                allow_redirects=False,
            ) as resp:
                self._absorb_set_cookies(resp)
                content_type = resp.headers.get("Content-Type", "")
                location = resp.headers.get("Location", "")
                text = await resp.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise ImaProtectApiError(f"Network error calling {url}: {err}") from err

        if resp.status in (301, 302, 303, 307, 308):
            if LOGIN_PATH in location or "login" in location.lower():
                raise ImaProtectAuthError("Session expired (redirected to login)")
            raise ImaProtectApiError(f"Unexpected redirect ({resp.status}) to {location}")

        if resp.status in (401, 403):
            raise ImaProtectAuthError(
                f"Authentication or WAF denied access (HTTP {resp.status})"
            )

        if resp.status >= 400:
            raise ImaProtectApiError(f"HTTP {resp.status} from {url}: {text[:200]}")

        return resp.status, content_type, text

    async def async_get_status(self) -> str:
        """Fetch current alarm status ('off', 'partial', or 'on')."""
        _, content_type, text = await self._request("GET", STATUS_URL)

        if "text/html" in content_type.lower() and LOGIN_PATH in text:
            raise ImaProtectAuthError("Session expired (received HTML login page)")

        try:
            data = json.loads(text)
        except json.JSONDecodeError as err:
            raise ImaProtectApiError(f"Invalid JSON from status endpoint: {text[:200]}") from err

        if not isinstance(data, str):
            raise ImaProtectApiError(f"Unexpected status payload type: {data!r}")

        status = data.strip().lower()
        if status not in VALID_STATUSES:
            _LOGGER.warning("Received unknown IMA Protect alarm status: %s", status)
        return status

    async def async_get_csrf_token(self) -> str:
        """Fetch the CSRF token embedded in the <alarm-status> element."""
        _, _, html = await self._request(
            "GET",
            MANAGEMENT_URL,
            extra_headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        if 'name="_username"' in html or "login_check" in html:
            raise ImaProtectAuthError("Session expired while fetching CSRF token")

        match = _ALARM_TOKEN_RE.search(html)
        if not match:
            raise ImaProtectApiError("Could not find <alarm-status token=...> on management page")
        return match.group(1)

    async def async_set_status(self, target_status: str) -> None:
        """Change alarm status ('off', 'partial', or 'on')."""
        if target_status not in VALID_STATUSES:
            raise ValueError(f"Unsupported alarm status: {target_status}")

        csrf_token = await self.async_get_csrf_token()
        _, _, text = await self._request(
            "POST",
            STATUS_URL,
            json_body={"status": target_status, "token": csrf_token},
            extra_headers={"Content-Type": "application/json"},
        )

        try:
            data = json.loads(text)
        except json.JSONDecodeError as err:
            raise ImaProtectApiError(f"Invalid JSON on status update: {text[:200]}") from err

        if isinstance(data, str) and data.strip().lower() == "ok":
            return

        raise ImaProtectApiError(f"Unexpected response updating status: {data!r}")

    async def async_get_contract_summary(self) -> dict[str, Any]:
        """Fetch basic contract metadata (used only to verify/label the hub)."""
        _, _, text = await self._request("GET", CONTRACT_URL)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as err:
            raise ImaProtectApiError("Invalid JSON from contract endpoint") from err
        if not isinstance(data, dict):
            raise ImaProtectApiError("Unexpected contract payload")
        return data
