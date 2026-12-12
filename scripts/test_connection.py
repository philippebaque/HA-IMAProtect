#!/usr/bin/env python3
"""Standalone read-only test script for IMA Protect session cookies.

Usage:
  python3 scripts/test_connection.py
  (then paste your Cookie header when prompted, or pass via IMA_COOKIES env var)
"""

from __future__ import annotations

import getpass
import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE_URL = "https://www.imaprotect.com"
STATUS_URL = f"{BASE_URL}/fr/client/management/status"
MANAGEMENT_URL = f"{BASE_URL}/fr/client/management"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

ALARM_TOKEN_RE = re.compile(
    r'<alarm-status\b[^>]*\btoken=["\']([^"\']+)["\']',
    re.IGNORECASE,
)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


def _clean_cookie_header(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
        raw = raw[1:-1].strip()
    if raw.lower().startswith("cookie:"):
        raw = raw[7:].strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ('"', "'"):
        raw = raw[1:-1].strip()
    return raw


def _fetch(url: str, cookie_header: str, accept: str = "*/*") -> tuple[int, str, dict[str, str]]:
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": BASE_URL,
            "Referer": MANAGEMENT_URL,
            "User-Agent": USER_AGENT,
            "Cookie": cookie_header,
        },
        method="GET",
    )
    try:
        with opener.open(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace"), dict(resp.headers)
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace"), dict(err.headers)


def main() -> int:
    raw = os.environ.get("IMA_COOKIES")
    if not raw:
        raw = getpass.getpass("Colle ton header Cookie (saisie masquée) : ")
    cookie_header = _clean_cookie_header(raw)
    if not cookie_header:
        print("Erreur : header Cookie vide.", file=sys.stderr)
        return 1

    print("1) Test GET /fr/client/management/status ...")
    code, body, headers = _fetch(STATUS_URL, cookie_header)
    print(f"   HTTP {code}")
    if code in (301, 302, 303, 307, 308):
        print(f"   Redirection vers : {headers.get('Location')} -> session expirée / invalide.")
        return 2
    if code != 200:
        print(f"   Échec : {body[:200]}")
        return 2

    try:
        status = json.loads(body)
    except json.JSONDecodeError:
        print(f"   Réponse non-JSON : {body[:200]}")
        return 2
    print(f"   État actuel de l'alarme : {status!r}")

    print("2) Test GET /fr/client/management (vérification du token CSRF) ...")
    code_m, html, headers_m = _fetch(
        MANAGEMENT_URL,
        cookie_header,
        accept="text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    )
    print(f"   HTTP {code_m}")
    if code_m != 200:
        print(f"   Échec / redirection : {headers_m.get('Location', '')}")
        return 3

    match = ALARM_TOKEN_RE.search(html)
    if match:
        print(f"   Token CSRF détecté (<alarm-status token=...>, longueur={len(match.group(1))}).")
    else:
        print("   Attention : balise <alarm-status token=...> introuvable dans la page.")
        return 3

    print("Succès : la session est valide pour lecture et pilotage.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
