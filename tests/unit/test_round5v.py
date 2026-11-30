# START OF FILE tests/unit/test_round5v.py
"""
Round 5v: the run of 2026-11-30 17:54 - 20:51 (WiFi_Snake_Multiplayer_Game, qwen3.5:4b on BigBOY behind Cloudflare,
tev1:0.8b on the laptop). Five kick-off tasks were done by 18:09; at 18:16:40 one silent cut switched the server to the
Round 5t TEXT tool calls - and from then on no reply delivered a tool call: Ollama's own qwen3.5 tool parser reads a call
written as text too, and in a streamed reply sends it as message.tool_calls, which the streamed path did not read.
1,883 replies came back with only thinking or nothing; nothing was finished in the last 2 h 35 min.

1. The streamed path takes message.tool_calls.
2. OLLAMA_TEXT_TOOL_CALLS is off by default; a native tool reply a proxy cut after a minute or more is returned to the
   agent as a reply too slow for the connection - its notice says to write in smaller parts - instead of a connection
   error that retries the same request.
"""
import asyncio
import json
import logging
import types
from contextlib import contextmanager
from pathlib import Path

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order

REPO = Path(__file__).resolve().parents[2]
TOOLS = [{"type": "function", "function": {"name": "file_system", "description": "Read and write project files.",
                                            "parameters": {"type": "object", "properties": {
                                                "action": {"type": "string"}, "filename": {"type": "string"},
                                                "content": {"type": "string"}}}}}]
CALL = {"id": "call_1", "function": {"index": 0, "name": "file_system",
                                     "arguments": {"action": "write", "filename": "tests/server.test.js", "content": "x"}}}


def run(coro):
    return asyncio.run(coro)


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    from src.config.settings import settings
    from src.llm_providers.text_tool_calls import forget_text_tool_calls
    monkeypatch.setattr(settings, "NATIVE_TOOL_CALLING_ENABLED", True)
    forget_text_tool_calls()
    yield
    forget_text_tool_calls()


async def _serve(handler):
    from aiohttp import web
    app = web.Application()
    app.router.add_post("/api/chat", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


def _complete(provider_kwargs, handler):
    from src.llm_providers.ollama_provider import OllamaProvider
    registry = types.SimpleNamespace(get_model_info=lambda model: {"model_capabilities": ["completion", "tools"]})

    async def go():
        runner, url = await _serve(handler)
        try:
            provider = OllamaProvider(base_url=url, model_registry=registry)
            return [e async for e in provider.stream_completion(model="qwen3.5:4b-q4_K_M", temperature=0.6,
                                                                  max_tokens=64, **provider_kwargs)]
        finally:
            await runner.cleanup()
    with quiet():
        return run(go())


# ============================================================================================ 1. streamed tool calls
def test_a_streamed_reply_delivers_its_tool_calls():
    payloads = []

    async def chat(request):
        from aiohttp import web
        payloads.append(await request.json())
        lines = [{"message": {"role": "assistant", "content": "", "thinking": "I write the tests."}, "done": False},
                 {"message": {"role": "assistant", "content": "", "tool_calls": [CALL]}, "done": False},
                 {"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop",
                  "prompt_eval_count": 25069, "eval_count": 362}]
        return web.Response(status=200, content_type="application/x-ndjson",
                            body=("\n".join(json.dumps(line) for line in lines) + "\n").encode())
    events = _complete({"messages": [{"role": "user", "content": "write the tests"}]}, chat)
    assert payloads[0]["stream"] is True and "tools" not in payloads[0]             # a plain streamed request
    calls = [e for e in events if e.get("type") == "native_tool_calls"]
    assert calls == [{"type": "native_tool_calls", "tool_calls": [CALL]}]
    finish = [e for e in events if e.get("type") == "finish_info"]
    assert finish and finish[0]["output_tokens"] == 362
    assert events.index(calls[0]) < events.index(finish[0])


def test_the_finish_line_counts_streamed_tool_calls(caplog):
    from src.llm_providers.ollama_provider import log_ollama_finish
    done = {"done": True, "done_reason": "stop", "eval_count": 5, "message": {"content": ""}}
    with caplog.at_level(logging.INFO):
        log_ollama_finish(done, thinking_chars=0, content_chars=0, thinking_text="", tool_calls=2)
        log_ollama_finish(dict(done, message={"content": "", "tool_calls": [CALL]}))
    assert "tool_calls=2" in caplog.text and "tool_calls=1" in caplog.text


# ============================================================================================ 2. a cut too slow for the proxy
def _cut(payloads):
    async def chat(request):
        from aiohttp import web
        payloads.append(await request.json())
        return web.Response(status=200, content_type="application/x-ndjson", body=b"")   # the proxy's cut
    return chat


def test_text_tool_calls_are_off_by_default(monkeypatch):
    from src.config.settings import settings
    from src.llm_providers.text_tool_calls import text_tool_calls_mode
    source = (REPO / "src" / "config" / "settings.py").read_text(encoding="utf-8")
    assert 'os.getenv("OLLAMA_TEXT_TOOL_CALLS", "off")' in source and 'else "off"' in source
    for value in (None, "", "sometimes"):
        monkeypatch.setattr(settings, "OLLAMA_TEXT_TOOL_CALLS", value, raising=False)
        assert text_tool_calls_mode() == "off"


def test_a_slow_silent_cut_goes_back_to_the_agent(monkeypatch):
    import src.llm_providers.ollama_provider as provider_module
    from src.config.settings import settings
    monkeypatch.setattr(settings, "OLLAMA_TEXT_TOOL_CALLS", "off", raising=False)
    monkeypatch.setattr(provider_module, "SILENT_CUT_SLOW_SECONDS", 0.0)
    payloads = []
    events = _complete({"messages": [{"role": "user", "content": "write src/server.py"}], "tools": TOOLS}, _cut(payloads))
    assert len(payloads) == 1 and payloads[0]["tools"]                                # not asked again, not as text
    assert not any(e.get("type") == "error" for e in events)
    finish = [e for e in events if e.get("type") == "finish_info"]
    assert len(finish) == 1 and finish[0]["done_reason"] == "stop" and finish[0]["connection_cut_seconds"] >= 0
    assert finish[0]["output_tokens"] == provider_module.TOO_SLOW_OUTPUT_TOKENS
    assert any(e.get("type") == "status" and "asked to make it smaller" in e.get("content", "") for e in events)
    from src.llm_providers import text_tool_calls
    assert not text_tool_calls._TEXT_TOOL_SERVERS                                     # nothing switched to text


def test_a_quick_silent_cut_stays_a_connection_error(monkeypatch):
    import src.llm_providers.ollama_provider as provider_module
    from src.config.settings import settings
    monkeypatch.setattr(settings, "OLLAMA_TEXT_TOOL_CALLS", "off", raising=False)
    monkeypatch.setattr(provider_module, "SILENT_CUT_SLOW_SECONDS", 3600.0)
    payloads = []
    events = _complete({"messages": [{"role": "user", "content": "x"}], "tools": TOOLS}, _cut(payloads))
    assert len(payloads) == 1
    assert any("carried nothing" in e.get("content", "") for e in events if e.get("type") == "error")
    assert not any(e.get("type") == "finish_info" for e in events)


def test_the_agent_counts_it_as_lost_output_and_is_told_to_write_in_parts(monkeypatch):
    from src.agents.core import Agent
    from src.agents.cycle_handler import SMALL_LOST_CALL_TOKENS, lost_output_notice
    import src.agents.core as core_module
    from src.llm_providers.ollama_provider import too_slow_finish_event
    monkeypatch.setattr(core_module.settings, "NATIVE_TOOL_CALLING_ENABLED", True)

    class _Provider:
        async def stream_completion(self, messages, model, temperature, max_tokens=None, tools=None, **kwargs):
            yield {"type": "status", "content": "The tool call took longer than the connection ..."}
            yield too_slow_finish_event(128.4)

    async def no_workflow(*_args, **_kwargs):
        return None
    tools = {"file_system": types.SimpleNamespace(auth_level="worker", get_json_schema=lambda: {"name": "file_system"})}
    manager = types.SimpleNamespace(
        tool_executor=types.SimpleNamespace(tools=tools),
        workflow_manager=types.SimpleNamespace(process_agent_output_for_workflow=no_workflow,
                                               resolve_state_alias=lambda t, s: s, is_valid_state=lambda t, s: True,
                                               _valid_states={}),
        cycle_handler=None)
    agent = Agent({"agent_id": "W2", "config": {"agent_type": "worker", "provider": "ollama", "model": "m"}}, _Provider(),
                  manager)
    agent.state = "worker_work"
    agent.ensure_sandbox_exists = lambda: True

    async def go():
        return [event async for event in agent.process_message()]
    with quiet():
        events = run(go())
    assert not [e for e in events if e.get("type") == "error"]                       # no retry / failover
    assert agent._last_reply_output_lost and agent._last_reply_connection_cut == 128
    assert agent._last_reply_lost_tokens > SMALL_LOST_CALL_TOKENS
    assert agent._consecutive_unusable_replies == 1
    notice = lost_output_notice(agent)
    assert notice.startswith("[Framework Notice]: Your last reply produced NOTHING that arrived (1 time(s) in a row): the "
                             "connection to the model server ended after 128 s")
    assert "file_system 'write', then add the rest with 'append'" in notice and "malformed" not in notice
    agent._last_reply_connection_cut = 0
    assert "Most likely the tool call was malformed" in lost_output_notice(agent)      # the old notice otherwise


def test_docs_and_env_name_the_change():
    env_example = (REPO / ".env.example").read_text(encoding="utf-8")
    assert "\nOLLAMA_TEXT_TOOL_CALLS=off\n" in env_example and "Round 5v" in env_example
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert "Round 5v" in readme and "ollama/ollama#19854" in readme

# END OF FILE tests/unit/test_round5v.py
