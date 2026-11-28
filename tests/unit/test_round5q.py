# START OF FILE tests/unit/test_round5q.py
"""
Round 5q: credentials for a remote Ollama server (src/config/ollama_auth.py).

Ollama has no authentication of its own; a server published on the internet is protected in front of it (a reverse
proxy that checks a bearer token, or Cloudflare Access with a service token) and the framework sends those credentials -
only to the servers listed in OLLAMA_API_URLS, never to a scanned or default localhost Ollama.
"""
import asyncio

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.config.ollama_auth import auth_failure_hint, ollama_auth_headers

REMOTE = "https://ollama.example.com"


@pytest.fixture
def env(monkeypatch):
    for k in ("OLLAMA_API_URLS", "OLLAMA_API_KEY", "OLLAMA_CF_ACCESS_CLIENT_ID", "OLLAMA_CF_ACCESS_CLIENT_SECRET", "OLLAMA_AUTH_HOSTS"):
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def test_no_credentials_means_no_headers(env):
    env.setenv("OLLAMA_API_URLS", REMOTE)
    assert ollama_auth_headers(REMOTE) == {}


def test_bearer_token_and_cloudflare_access_go_to_a_listed_server(env):
    env.setenv("OLLAMA_API_URLS", f"http://192.168.1.5:11434, {REMOTE}")
    env.setenv("OLLAMA_API_KEY", " s3cret ")
    env.setenv("OLLAMA_CF_ACCESS_CLIENT_ID", "id.access")
    env.setenv("OLLAMA_CF_ACCESS_CLIENT_SECRET", "cf-secret")
    assert ollama_auth_headers(REMOTE) == {
        "Authorization": "Bearer s3cret", "CF-Access-Client-Id": "id.access", "CF-Access-Client-Secret": "cf-secret"}
    # Same host and port, written differently.
    assert ollama_auth_headers("https://OLLAMA.example.com:443/") == ollama_auth_headers(REMOTE)


def test_half_a_cloudflare_token_is_not_sent(env):
    env.setenv("OLLAMA_API_URLS", REMOTE)
    env.setenv("OLLAMA_CF_ACCESS_CLIENT_ID", "id.access")
    assert ollama_auth_headers(REMOTE) == {}


def test_credentials_never_go_to_unlisted_servers(env):
    env.setenv("OLLAMA_API_URLS", REMOTE)
    env.setenv("OLLAMA_API_KEY", "s3cret")
    assert ollama_auth_headers("http://localhost:11434") == {}           # the default localhost Ollama
    assert ollama_auth_headers("http://192.168.1.77:11434") == {}        # one found by the network scan
    assert ollama_auth_headers("http://ollama.example.com:11434") == {}  # same host, another port
    assert ollama_auth_headers("") == {}


def test_auth_hosts_narrow_the_listed_servers(env):
    env.setenv("OLLAMA_API_URLS", f"http://192.168.1.5:11434,{REMOTE}")
    env.setenv("OLLAMA_API_KEY", "s3cret")
    env.setenv("OLLAMA_AUTH_HOSTS", "ollama.example.com")
    assert ollama_auth_headers(REMOTE) == {"Authorization": "Bearer s3cret"}
    assert ollama_auth_headers("http://192.168.1.5:11434") == {}
    env.setenv("OLLAMA_AUTH_HOSTS", "192.168.1.5:11434")
    assert ollama_auth_headers("http://192.168.1.5:11434") == {"Authorization": "Bearer s3cret"}
    assert ollama_auth_headers(REMOTE) == {}


def test_auth_failure_hint(env):
    env.setenv("OLLAMA_API_URLS", REMOTE)
    assert auth_failure_hint(200, REMOTE) == ""
    assert "asks for credentials" in auth_failure_hint(403, REMOTE)
    env.setenv("OLLAMA_API_KEY", "wrong")
    assert "refused the credentials" in auth_failure_hint(401, REMOTE)
    assert "wrong" not in auth_failure_hint(401, REMOTE), "the token itself is never logged"


def test_the_provider_session_carries_the_credentials(env):
    from src.llm_providers.ollama_provider import OllamaProvider
    env.setenv("OLLAMA_API_URLS", REMOTE)
    env.setenv("OLLAMA_API_KEY", "s3cret")

    async def headers_of(base_url):
        session = await OllamaProvider(base_url=base_url)._create_request_session()
        try:
            return dict(session.headers)
        finally:
            await session.close()

    remote = asyncio.run(headers_of(REMOTE))
    assert remote.get("Authorization") == "Bearer s3cret"
    assert remote.get("Accept") == "application/json, text/event-stream"
    assert "Authorization" not in asyncio.run(headers_of("http://192.168.1.77:11434"))

# END OF FILE tests/unit/test_round5q.py
