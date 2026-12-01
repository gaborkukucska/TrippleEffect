# START OF FILE tests/conftest.py
"""
Round 5w: the tests do not use the developer's own decision-model and text-tool-call settings.

settings are read from the developer's .env and config.yaml at import. With DECISION_MODELS_ENABLED=true in .env (the
two-device setup of 2026-11-30), every Guardian review in the tests first asked the real decision server: on 2026-12-01
test_round1s's Guardian status tests failed (the review was still waiting for that server when the test looked), and
on a machine without that .env they passed. Each test starts with decision models off and native tool calls only; a
test that needs them switches them on itself (monkeypatch), as test_round5t / 5u / 5v do.
"""
import pytest


@pytest.fixture(autouse=True)
def _no_local_decision_or_text_tool_settings(monkeypatch):
    try:
        from src.config.settings import settings
    except Exception:  # a test that runs without the framework's settings
        yield
        return
    monkeypatch.setattr(settings, "DECISION_MODELS_ENABLED", False, raising=False)
    monkeypatch.setattr(settings, "OLLAMA_TEXT_TOOL_CALLS", "off", raising=False)
    try:
        from src.llm_providers.decision_client import reset_decision_client
        reset_decision_client()
    except Exception:
        reset_decision_client = None
    yield
    if reset_decision_client:
        reset_decision_client()

# END OF FILE tests/conftest.py
