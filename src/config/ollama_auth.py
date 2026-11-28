# START OF FILE src/config/ollama_auth.py
"""
Round 5q: credentials for a remote Ollama server.

Ollama itself has no authentication: anyone who can reach a published Ollama server can run models on its GPU.
A server published on the internet (a Cloudflare tunnel, a reverse proxy) is protected in front of Ollama, and the
framework sends the credentials that front end asks for:

* `OLLAMA_API_KEY` -> `Authorization: Bearer <key>` (a reverse proxy such as Caddy or nginx that checks a token).
* `OLLAMA_CF_ACCESS_CLIENT_ID` + `OLLAMA_CF_ACCESS_CLIENT_SECRET` -> `CF-Access-Client-Id` / `CF-Access-Client-Secret`
  (a Cloudflare Access service token in front of a Cloudflare tunnel).

Credentials go ONLY to the servers named in `OLLAMA_API_URLS` (same host and port), never to an Ollama found by the
local network scan or to the default localhost one: a scanned address on a shared network can be anybody's machine.
`OLLAMA_AUTH_HOSTS` (comma-separated host names, or host:port) narrows them to some of the listed servers.

Round 5r: credentials never reach the log - `loggable_headers()` masks the credential headers of requests and answers.
"""
import os
from typing import Any, Dict, List, Set, Tuple
from urllib.parse import urlparse


def url_host_port(url: str) -> Tuple[str, int]:
    """(lower-case host, port) of an http(s) URL, as model_registry.url_host_port (kept here: no import cycle)."""
    parsed = urlparse(url if "//" in url else f"http://{url}")
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError:
        port = None
    return host, port or (443 if parsed.scheme == "https" else 80)


def _listed_servers() -> Set[Tuple[str, int]]:
    urls: List[str] = [u.strip() for u in os.getenv("OLLAMA_API_URLS", "").split(",") if u.strip()]
    return {url_host_port(u) for u in urls}


def _allowed_by_auth_hosts(host: str, port: int) -> bool:
    raw = os.getenv("OLLAMA_AUTH_HOSTS", "").strip()
    if not raw:
        return True
    for entry in (e.strip().lower() for e in raw.split(",") if e.strip()):
        if ":" in entry:
            h, _, p = entry.rpartition(":")
            if h == host and p.isdigit() and int(p) == port:
                return True
        elif entry == host:
            return True
    return False


def ollama_auth_headers(base_url: str) -> Dict[str, str]:
    """The credential headers for requests to `base_url`, or {} (not a listed server, or no credentials set)."""
    if not base_url:
        return {}
    host, port = url_host_port(base_url)
    if (host, port) not in _listed_servers() or not _allowed_by_auth_hosts(host, port):
        return {}
    headers: Dict[str, str] = {}
    key = os.getenv("OLLAMA_API_KEY", "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    cf_id = os.getenv("OLLAMA_CF_ACCESS_CLIENT_ID", "").strip()
    cf_secret = os.getenv("OLLAMA_CF_ACCESS_CLIENT_SECRET", "").strip()
    if cf_id and cf_secret:
        headers["CF-Access-Client-Id"] = cf_id
        headers["CF-Access-Client-Secret"] = cf_secret
    return headers


# Round 5r: headers whose values are credentials. 2026-11-28 15:36-22:01 the provider logged every request's headers in
# full ("Request Headers Sent: {...}"): the Cloudflare Access client id and secret of Round 5q were in every call of the
# log, and the "Set-Cookie: CF_Authorization=<JWT>" of the answers (a session token for the protected server) as well.
SENSITIVE_HEADER_NAMES = frozenset({
    "authorization", "proxy-authorization", "cookie", "set-cookie", "cf-access-client-id", "cf-access-client-secret",
    "cf-access-jwt-assertion", "cf-authorization", "x-api-key", "api-key",
})


def loggable_headers(headers: Any) -> Dict[str, str]:
    """Round 5r: the headers as a dict for the log, with the value of every credential header replaced by
    '[REDACTED: N chars]' (its length only shows that it is set). Never raises."""
    shown: Dict[str, str] = {}
    try:
        items = list(headers.items()) if hasattr(headers, "items") else list(headers or [])
    except Exception:
        return {}
    for item in items:
        try:
            name, value = item
        except (TypeError, ValueError):
            continue
        name, value = str(name), str(value)
        if name.strip().lower() in SENSITIVE_HEADER_NAMES:
            shown[name] = f"[REDACTED: {len(value)} chars]"
        else:
            shown[name] = value
    return shown


def auth_failure_hint(status: int, base_url: str) -> str:
    """A log hint when a server refuses the request for lack of credentials (HTTP 401 or 403)."""
    if status not in (401, 403):
        return ""
    if ollama_auth_headers(base_url):
        return (f"{base_url} refused the credentials (HTTP {status}): check OLLAMA_API_KEY / "
                "OLLAMA_CF_ACCESS_CLIENT_ID / OLLAMA_CF_ACCESS_CLIENT_SECRET.")
    return (f"{base_url} asks for credentials (HTTP {status}): set OLLAMA_API_KEY, or OLLAMA_CF_ACCESS_CLIENT_ID and "
            "OLLAMA_CF_ACCESS_CLIENT_SECRET, and list the server in OLLAMA_API_URLS.")

# END OF FILE src/config/ollama_auth.py
