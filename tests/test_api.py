"""Unit tests for the IMA Protect API client (without Home Assistant runtime)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock


def _load_api_module():
    """Load custom_components.imaprotect.api without requiring homeassistant."""
    root = Path(__file__).resolve().parents[1] / "custom_components" / "imaprotect"

    # Provide minimal stubs for homeassistant.const.Platform and aiohttp if absent.
    ha_mod = types.ModuleType("homeassistant")
    ha_const = types.ModuleType("homeassistant.const")
    ha_const.Platform = types.SimpleNamespace(ALARM_CONTROL_PANEL="alarm_control_panel")
    sys.modules.setdefault("homeassistant", ha_mod)
    sys.modules.setdefault("homeassistant.const", ha_const)

    if "aiohttp" not in sys.modules:
        try:
            import aiohttp  # noqa: F401
        except ImportError:
            aiohttp_stub = types.ModuleType("aiohttp")
            aiohttp_stub.ClientError = Exception
            aiohttp_stub.ClientSession = object
            aiohttp_stub.ClientResponse = object
            aiohttp_stub.ClientTimeout = lambda total=None: total
            sys.modules["aiohttp"] = aiohttp_stub

    pkg = types.ModuleType("custom_components.imaprotect")
    pkg.__path__ = [str(root)]
    sys.modules["custom_components"] = types.ModuleType("custom_components")
    sys.modules["custom_components.imaprotect"] = pkg

    const_spec = importlib.util.spec_from_file_location(
        "custom_components.imaprotect.const", root / "const.py"
    )
    const_mod = importlib.util.module_from_spec(const_spec)
    sys.modules["custom_components.imaprotect.const"] = const_mod
    const_spec.loader.exec_module(const_mod)

    api_spec = importlib.util.spec_from_file_location(
        "custom_components.imaprotect.api", root / "api.py"
    )
    api_mod = importlib.util.module_from_spec(api_spec)
    sys.modules["custom_components.imaprotect.api"] = api_mod
    api_spec.loader.exec_module(api_mod)
    return api_mod


api_mod = _load_api_module()


class _FakeHeaders(dict):
    def __init__(self, mapping: dict[str, str], set_cookies: list[str] | None = None):
        super().__init__(mapping)
        self._set_cookies = set_cookies or []

    def getall(self, key: str, default=None):
        if key.lower() == "set-cookie":
            return list(self._set_cookies)
        return default if default is not None else []


class _FakeResponse:
    def __init__(
        self,
        status: int,
        text_body: str,
        headers: dict[str, str] | None = None,
        set_cookies: list[str] | None = None,
    ):
        self.status = status
        self._text = text_body
        self.headers = _FakeHeaders(headers or {}, set_cookies)

    async def text(self) -> str:
        return self._text

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeSession:
    def __init__(self, responses: list[_FakeResponse]):
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict]] = []

    def request(self, method: str, url: str, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)


class TestImaProtectApi(unittest.IsolatedAsyncioTestCase):
    def test_parse_cookie_string(self):
        parsed = api_mod.parse_cookie_string('Cookie: "PHPSESSID=abc123; TS01=xyz; badpart"')
        self.assertEqual(parsed, {"PHPSESSID": "abc123", "TS01": "xyz"})

        parsed_json = api_mod.parse_cookie_string('{"PHPSESSID": "abc", "TS01": "xyz"}')
        self.assertEqual(parsed_json, {"PHPSESSID": "abc", "TS01": "xyz"})

    async def test_get_status_and_set_cookie_rotation(self):
        session = _FakeSession(
            [
                _FakeResponse(
                    200,
                    '"partial"',
                    headers={"Content-Type": "application/json"},
                    set_cookies=["TS013a2ec2=rotated_val; Path=/; HttpOnly; Secure"],
                )
            ]
        )
        client = api_mod.ImaProtectApiClient(session, "PHPSESSID=s1; TS013a2ec2=old_val")
        status = await client.async_get_status()
        self.assertEqual(status, "partial")
        self.assertEqual(client.cookies["TS013a2ec2"], "rotated_val")
        self.assertEqual(client.cookies["PHPSESSID"], "s1")

    async def test_set_status_extracts_csrf_and_posts(self):
        html = (
            '<div class="zoneContent">'
            '<alarm-status token="tok.123.xyz"></alarm-status>'
            "</div>"
        )
        session = _FakeSession(
            [
                _FakeResponse(200, html, headers={"Content-Type": "text/html"}),
                _FakeResponse(200, '"ok"', headers={"Content-Type": "application/json"}),
            ]
        )
        client = api_mod.ImaProtectApiClient(session, "PHPSESSID=s1")
        await client.async_set_status("on")

        self.assertEqual(len(session.calls), 2)
        self.assertEqual(session.calls[0][0], "GET")
        self.assertEqual(session.calls[1][0], "POST")
        self.assertEqual(
            session.calls[1][2]["json"],
            {"status": "on", "token": "tok.123.xyz"},
        )

    async def test_redirect_to_login_raises_auth_error(self):
        session = _FakeSession(
            [
                _FakeResponse(
                    302,
                    "",
                    headers={"Location": "https://www.imaprotect.com/fr/client/login"},
                )
            ]
        )
        client = api_mod.ImaProtectApiClient(session, "PHPSESSID=expired")
        with self.assertRaises(api_mod.ImaProtectAuthError):
            await client.async_get_status()


if __name__ == "__main__":
    unittest.main()
