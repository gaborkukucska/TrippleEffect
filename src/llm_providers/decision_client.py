# START OF FILE src/llm_providers/decision_client.py
"""
Round 5t: decision models - yes / no answers without generated text.

A decision model ("System One" model: Ollama's nimble, tev1, tev1:0.8b; OpenJev reproductions) reads a STATE and answers
typed questions with probabilities in one request: POST <server>/v1/systemone (Ollama 0.35+). The framework asks it the
narrow yes / no questions that a chat model answered with a whole generated reply before - the Constitutional Guardian's
"does this message keep every principle?" and "must the PM act now?" (src/agents/decision_gates.py). A confident answer
saves that reply; an unsure one, an error, a missing server or a text too long for it changes nothing (the chat model
decides, as before).

  request : {"model": ..., "state": <text or JSON>, "questions": {NAME: {"type": "noul", "instructions": ...,
             "criteria": {"true": ..., "false": ...}}}}
  answer  : {"answers": {NAME: {"type": "noul", "noul": <probability of true, 0..1>}}, "usage": {...}}
  limits  : local text + schema <= 64 KiB; the input must fit the model's loaded context window - it is never truncated
            (400), so a long state is not sent at all (DECISION_MAX_STATE_CHARS).

Settings (DECISION_*, .env or the `decision_models:` section of config.yaml; off by default): see src/config/settings.py.
The server is DECISION_MODEL_URL (e.g. a second, small device), else the first OLLAMA_API_URLS entry, else the local
Ollama. Credentials of Round 5q are sent only to servers listed in OLLAMA_API_URLS.

After a failure the client waits DECISION_RETRY_AFTER_SECONDS before it asks that server again (one warning each time),
so a missing decision server costs one timeout, not one per decision. Never raises.

Round 5u: after DECISION_MAX_FAILURES failures in a row (default 3; 0 = keep trying) decision models are OFF for the rest
of the run. 2026-11-29 22:21 - 2026-11-30 06:29 (one laptop, 6 GB of VRAM, tev1:0.8b on the same Ollama as the chat
model): all 49 requests timed out - Ollama loads a second model only when the first is idle, and two agents kept the 4B
busy - and 27 of the chat model's 35 reloads came within 4 minutes after one of them (loading the decision model pushed
the chat model out). A decision server that is also a chat server is named once, when the client is first made.
"""
import asyncio
import json
import logging
import re
import time
from typing import Any, Dict, Iterable, Optional

logger = logging.getLogger(__name__)

SYSTEMONE_PATH = "/v1/systemone"
LOCAL_TEXT_LIMIT_BYTES = 64 * 1024
DECISION_RETRY_AFTER_SECONDS = 120.0
DEFAULT_DECISION_MAX_FAILURES = 3
# Decision models are not chat models: they are kept out of the models an agent can be given (model_registry)
DECISION_MODEL_FAMILIES = ("nimble", "tev1", "openjev", "tinyjev", "jev-lite", "jev")
DECISION_CAPABILITIES = ("systemone", "decision")

_STATS: Dict[str, int] = {}


def note(kind: str) -> None:
    """Counts what the decision gates did (cleared, escalated, skipped, woke, unavailable, ...)."""
    _STATS[kind] = _STATS.get(kind, 0) + 1


def stats() -> Dict[str, int]:
    return dict(_STATS)


def decision_settings() -> Any:
    from src.config.settings import settings
    return settings


def decisions_enabled(use: Optional[str] = None) -> bool:
    """True when decision models are switched on (DECISION_MODELS_ENABLED) - and, for a use ('guardian', 'pm_wake'),
    that use too."""
    try:
        s = decision_settings()
        if not bool(getattr(s, "DECISION_MODELS_ENABLED", False)):
            return False
        if use == "guardian":
            return bool(getattr(s, "DECISION_GUARDIAN_ENABLED", True))
        if use == "pm_wake":
            return bool(getattr(s, "DECISION_PM_WAKE_ENABLED", True))
        return True
    except Exception:
        return False


def decision_server_url() -> str:
    """DECISION_MODEL_URL, else the first OLLAMA_API_URLS entry, else http://localhost:11434 (no trailing slash)."""
    s = decision_settings()
    url = str(getattr(s, "DECISION_MODEL_URL", "") or "").strip()
    if not url:
        urls = list(getattr(s, "OLLAMA_API_URLS", []) or [])
        url = urls[0] if urls else "http://localhost:11434"
    url = url.rstrip("/")
    return url[:-3] if url.endswith("/v1") else url


def _server_key(url: Any) -> str:
    """A server URL compared loosely: no scheme case, no trailing slash or /v1, localhost == 127.0.0.1."""
    text = str(url or "").strip().lower().rstrip("/")
    text = text[:-3] if text.endswith("/v1") else text
    return text.replace("://127.0.0.1", "://localhost").replace("://0.0.0.0", "://localhost")


def shares_chat_server(url: Any) -> bool:
    """Round 5u: True when the decision server is also a chat model server (OLLAMA_API_URLS, else the local Ollama)."""
    try:
        s = decision_settings()
        chat = list(getattr(s, "OLLAMA_API_URLS", []) or []) or ["http://localhost:11434"]
        return _server_key(url) in {_server_key(u) for u in chat}
    except Exception:
        return False


SHARED_SERVER_ADVICE = (
    "Ollama runs a second model only beside an idle first one when both fit into the GPU: a decision request waits until "
    "the chat model is idle (usually longer than DECISION_TIMEOUT_SECONDS) and loading the decision model can unload the "
    "chat model. Give the decision model its own Ollama - a second device, or a second Ollama on this computer that runs on "
    "the CPU (README: 'Decision models') - or switch decision models off (DECISION_MODELS_ENABLED=false).")


def is_decision_model(name: Any, capabilities: Optional[Iterable[str]] = None) -> bool:
    """True for a model that answers /v1/systemone questions and writes no text: the configured DECISION_MODEL, a known
    decision model family (nimble, tev1, openjev, ...), or one whose Ollama capabilities say so."""
    text = str(name or "").strip().lower()
    if not text:
        return False
    if any(str(c).strip().lower() in DECISION_CAPABILITIES for c in (capabilities or [])):
        return True
    try:
        configured = str(getattr(decision_settings(), "DECISION_MODEL", "") or "").strip().lower()
    except Exception:
        configured = ""
    bare = text[:-len(":latest")] if text.endswith(":latest") else text
    if configured and bare in (configured, configured[:-len(":latest")] if configured.endswith(":latest") else configured):
        return True
    base = bare.split(":", 1)[0].rsplit("/", 1)[-1]
    return any(base == family or base.startswith(family + "-") or base.startswith(family + "_") for family in
               DECISION_MODEL_FAMILIES)


class DecisionClient:
    """One decision server and model."""

    def __init__(self, base_url: str, model: str, timeout: float, max_failures: int = DEFAULT_DECISION_MAX_FAILURES):
        self.base_url = str(base_url).rstrip("/")
        self.model = str(model)
        self.timeout = float(timeout)
        self.max_failures = max(0, int(max_failures))
        self._unavailable_until = 0.0
        self._failures_in_a_row = 0
        self.given_up = False

    def available(self) -> bool:
        return not self.given_up and time.monotonic() >= self._unavailable_until

    def _fail(self, why: str) -> None:
        self._unavailable_until = time.monotonic() + DECISION_RETRY_AFTER_SECONDS
        self._failures_in_a_row += 1
        note("unavailable")
        shared = shares_chat_server(self.base_url)
        if self.max_failures and self._failures_in_a_row >= self.max_failures:
            # Round 5u: a server that failed this often in a row is not asked again in this run
            self.given_up = True
            note("given_up")
            logger.warning(f"Decision model: '{self.model}' at {self.base_url} not usable ({why}) - {self._failures_in_a_row} "
                           f"failures in a row (DECISION_MAX_FAILURES={self.max_failures}): decision models are OFF for the "
                           f"rest of this run; the chat model decides." + (f" {self.base_url} is also the chat model's "
                           f"server: {SHARED_SERVER_ADVICE}" if shared else ""))
            return
        logger.warning(f"Decision model: '{self.model}' at {self.base_url} not usable ({why}); the chat model decides, and "
                       f"the decision server is asked again in {DECISION_RETRY_AFTER_SECONDS:g} s"
                       + (f" (failure {self._failures_in_a_row} of {self.max_failures} in a row before decision models are "
                          "switched off for this run)." if self.max_failures else "."))

    async def noul(self, name: str, state: Any, instructions: str, criteria: Optional[Dict[str, str]] = None,
                   max_state_chars: Optional[int] = None) -> Optional[float]:
        """The probability (0..1) that the answer to a yes / no question about `state` is TRUE, or None (no answer:
        switched off, unavailable, too long, an error). Never raises."""
        try:
            if not self.available():
                return None
            state_text = state if isinstance(state, str) else json.dumps(state, ensure_ascii=False)
            if max_state_chars and len(state_text) > int(max_state_chars):
                note("too_long")
                logger.info(f"Decision model: the state for '{name}' has {len(state_text):,} characters (more than "
                            f"DECISION_MAX_STATE_CHARS={int(max_state_chars):,}); the chat model decides.")
                return None
            question: Dict[str, Any] = {"type": "noul", "instructions": instructions}
            if criteria:
                question["criteria"] = {k: criteria[k] for k in ("false", "true") if k in criteria}
            payload = {"model": self.model, "state": state_text, "questions": {name: question}}
            body = json.dumps(payload, ensure_ascii=False)
            if len(body.encode("utf-8")) > LOCAL_TEXT_LIMIT_BYTES - 512:
                note("too_long")
                logger.info(f"Decision model: the request for '{name}' is larger than 64 KiB; the chat model decides.")
                return None
            import aiohttp
            from src.config.ollama_auth import ollama_auth_headers
            headers = {"Content-Type": "application/json", **ollama_auth_headers(self.base_url)}
            started = time.monotonic()
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(self.base_url + SYSTEMONE_PATH, data=body.encode("utf-8"), headers=headers) as resp:
                    text = await resp.text()
                    if resp.status != 200:
                        self._fail(status_reason(resp.status, text, self.model))
                        return None
            data = json.loads(text)
            answer = (data.get("answers") or {}).get(name) or {}
            value = answer.get("noul")
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.0 <= float(value) <= 1.0:
                self._fail(f"the answer had no probability: {text[:200]}")
                return None
            logger.debug(f"Decision model: '{name}' = {float(value):.3f} in {time.monotonic() - started:.2f} s")
            self._failures_in_a_row = 0
            return float(value)
        except asyncio.CancelledError:
            raise
        except asyncio.TimeoutError:
            self._fail(f"no answer within {self.timeout:g} s (DECISION_TIMEOUT_SECONDS)")
            return None
        except Exception as err:
            self._fail(f"{type(err).__name__}: {err}")
            return None


def status_reason(status: int, text: str, model: str) -> str:
    """Why a /v1/systemone request failed, in words."""
    error = ""
    try:
        error = str((json.loads(text) or {}).get("error") or "")
    except Exception:
        error = re.sub(r"\s+", " ", str(text or ""))[:160]
    if status == 404 and "model" in error.lower():
        return f"404: the model is not on that server - `ollama pull {model}` there ({error})"
    if status == 404:
        return "404: the server has no /v1/systemone - decision models need Ollama 0.35 or later"
    if status == 400:
        return (f"400: {error or 'invalid request'} - a state longer than the model's context window is refused; lower "
                "DECISION_MAX_STATE_CHARS or give the model a larger window (OLLAMA_CONTEXT_LENGTH on that server)")
    if status in (401, 403):
        return f"{status}: the server wants credentials ({error})"
    return f"{status}: {error or 'error'}"


_CLIENT: Optional[DecisionClient] = None


def decision_client() -> Optional[DecisionClient]:
    """The client for the configured server and model (rebuilt when the settings change), or None when switched off."""
    global _CLIENT
    if not decisions_enabled():
        return None
    s = decision_settings()
    url, model = decision_server_url(), str(getattr(s, "DECISION_MODEL", "") or "").strip()
    timeout = float(getattr(s, "DECISION_TIMEOUT_SECONDS", 10.0) or 10.0)
    try:
        max_failures = int(getattr(s, "DECISION_MAX_FAILURES", DEFAULT_DECISION_MAX_FAILURES))
    except (TypeError, ValueError):
        max_failures = DEFAULT_DECISION_MAX_FAILURES
    if not model:
        return None
    if _CLIENT is None or (_CLIENT.base_url, _CLIENT.model, _CLIENT.timeout, _CLIENT.max_failures) != \
            (url, model, timeout, max(0, max_failures)):
        _CLIENT = DecisionClient(url, model, timeout, max_failures)
        # Round 5u: said here - the settings are read before the log is set up, so their line never reached the log
        limit = (f"off for the run after {max_failures} failures in a row" if max_failures > 0 else
                 "never switched off by failures")
        logger.info(f"Decision models ON: '{model}' at {url} (timeout {timeout:g} s, {limit}).")
        if shares_chat_server(url):
            logger.warning(f"Decision model server {url} is also the chat model's server. {SHARED_SERVER_ADVICE}")
    return _CLIENT


def reset_decision_client() -> None:
    """For tests."""
    global _CLIENT
    _CLIENT = None
    _STATS.clear()

# END OF FILE src/llm_providers/decision_client.py
