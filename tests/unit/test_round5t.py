# START OF FILE tests/unit/test_round5t.py
"""
Round 5t.

1. The 9B run of 2026-11-29 10:13-10:35 (qwen3.5:9b-q4_K_M on a remote Ollama behind Cloudflare, 8-17 output tokens/s):
   W1's request to write src/server.py got its headers, then nothing - Ollama sends a native tool call only when it is
   complete - and the proxy closed the connection after ~128 s: "the reply ended before Ollama said it was done and
   carried nothing", four times, then failover was exhausted. Such a request is now asked again with the tools written
   into the prompt as TEXT (the reply streams), and later tool requests to that server and model are sent that way.
2. Decision models (yes / no without generated text, POST /v1/systemone): the Constitutional Guardian's pre-check and the
   PM wake gate; off by default (DECISION_MODELS_ENABLED); settings in .env or config.yaml `decision_models:`.
3. A save of config.yaml from the UI kept only 'agents' - it would have dropped the decision_models section.
"""
import asyncio
import importlib.util
import json
import logging
import types
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

import src.agents  # noqa: F401 - resolves pre-existing circular import order

REPO = Path(__file__).resolve().parents[2]


def run(coro):
    return asyncio.run(coro)


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


async def _serve(routes):
    """routes: {path: async handler(request)}; (runner, base url)."""
    from aiohttp import web
    app = web.Application()
    for path, handler in routes.items():
        app.router.add_post(path, handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


TOOLS = [{"type": "function", "function": {"name": "file_system", "description": "Read and write project files.",
                                            "parameters": {"type": "object", "properties": {
                                                "action": {"type": "string"}, "filename": {"type": "string"},
                                                "content": {"type": "string"}}}}}]
SERVER_PY = 'from flask import Flask\n\napp = Flask(__name__)\n\n\n@app.route("/")\ndef index():\n    return "Snake \\\\o/ \\"ok\\""\n'


# ============================================================================================ 1. text tool calls
@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    from src.config.settings import settings
    from src.llm_providers.decision_client import reset_decision_client
    from src.llm_providers.text_tool_calls import forget_text_tool_calls
    monkeypatch.setattr(settings, "NATIVE_TOOL_CALLING_ENABLED", True)
    monkeypatch.setattr(settings, "OLLAMA_TEXT_TOOL_CALLS", "auto", raising=False)
    monkeypatch.setattr(settings, "DECISION_MODELS_ENABLED", False, raising=False)
    forget_text_tool_calls()
    reset_decision_client()
    yield
    forget_text_tool_calls()
    reset_decision_client()


def test_a_reply_that_carried_nothing_is_a_silent_cut():
    from src.llm_providers.ollama_provider import collect_ndjson_reply, complete_reply_events
    from src.llm_providers.text_tool_calls import is_silent_cut
    cut, _chars, _text = collect_ndjson_reply([])   # 2026-11-29 10:26:15: headers, then the connection closed
    events = complete_reply_events(cut)
    assert is_silent_cut(events)
    thinking_only = collect_ndjson_reply([json.dumps({"message": {"thinking": "I will write it"}})])[0]
    assert is_silent_cut(complete_reply_events(thinking_only))
    done, _c, _t = collect_ndjson_reply([json.dumps({"message": {"content": "hi"}, "done": True})])
    assert not is_silent_cut(complete_reply_events(done))
    assert not is_silent_cut([{"type": "error", "content": "[Ollama Error]: Status 500"}])
    assert not is_silent_cut([])


def test_a_text_call_round_trips_through_the_parser():
    from src.llm_providers.text_tool_calls import render_text_call
    from src.llm_providers.tool_call_format import function_tag_tool_calls
    text = render_text_call("file_system", {"action": "write", "filename": "src/server.py", "content": SERVER_PY})
    assert text.startswith("<tool_call>\n<function=file_system>\n<parameter=action>\nwrite\n</parameter>")
    calls, rest = function_tag_tool_calls(text, ["file_system"])
    assert rest == "" and calls[0]["function"] == {"name": "file_system", "arguments": {
        "action": "write", "filename": "src/server.py", "content": SERVER_PY}}
    chunks = render_text_call("code_editor", {"action": "replace_chunks", "chunks": [{"search": "a", "replace": "b"}]})
    assert function_tag_tool_calls(chunks, ["code_editor"])[0][0]["function"]["arguments"]["chunks"] == [
        {"search": "a", "replace": "b"}]


def test_the_text_request_carries_the_tools_and_the_earlier_calls():
    from src.llm_providers.text_tool_calls import text_tool_call_messages
    history = [{"role": "system", "content": "worker prompt"}, {"role": "user", "content": "go"},
               {"role": "assistant", "content": "", "tool_calls": [
                   {"id": "c1", "function": {"name": "file_system", "arguments": {"action": "list"}}}]},
               {"role": "tool", "tool_call_id": "c1", "name": "file_system", "content": "src/ (empty)"}]
    messages = text_tool_call_messages(history, TOOLS)
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "tool"]
    note = messages[0]["content"]
    assert note.startswith("worker prompt\n\n# Tools\n") and '"name": "file_system"' in note
    assert "<function=FUNCTION_NAME>" in note
    assert text_tool_call_messages([{"role": "user", "content": "x"}], TOOLS)[0]["content"].startswith("# Tools\n")
    assert messages[2] == {"role": "assistant", "content": "<tool_call>\n<function=file_system>\n<parameter=action>\nlist\n"
                                                           "</parameter>\n</function>\n</tool_call>"}
    assert history[2]["tool_calls"]                                                  # the agent's history is unchanged


def test_a_silent_cut_is_asked_again_as_text_and_remembered():
    from src.llm_providers.ollama_provider import OllamaProvider
    from src.llm_providers.text_tool_calls import text_tool_calls_wanted
    payloads = []
    write = '<tool_call>\n<function=file_system>\n<parameter=action>\nwrite\n</parameter>\n</function>\n</tool_call>'

    async def chat(request):
        from aiohttp import web
        body = await request.json()
        payloads.append(body)
        if body.get("tools"):
            return web.Response(status=200, content_type="application/x-ndjson", body=b"")   # the proxy's cut
        lines = [json.dumps({"message": {"role": "assistant", "content": part}, "done": False}) for part in
                 (write[:40], write[40:])]
        lines.append(json.dumps({"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop",
                                 "prompt_eval_count": 10, "eval_count": 30}))
        return web.Response(status=200, content_type="application/x-ndjson", body=("\n".join(lines) + "\n").encode())

    registry = types.SimpleNamespace(get_model_info=lambda model: {"model_capabilities": ["completion", "tools"]})
    history = [{"role": "system", "content": "w"}, {"role": "user", "content": "write src/server.py"}]

    async def go():
        runner, url = await _serve({"/api/chat": chat})
        try:
            provider = OllamaProvider(base_url=url, model_registry=registry)
            first = [e async for e in provider.stream_completion(messages=history, model="qwen3.5:9b-q4_K_M",
                                                                   temperature=0.6, max_tokens=64, tools=TOOLS)]
            second = [e async for e in provider.stream_completion(messages=history, model="qwen3.5:9b-q4_K_M",
                                                                    temperature=0.6, max_tokens=64, tools=TOOLS)]
            return url, first, second
        finally:
            await runner.cleanup()
    with quiet():
        url, first, second = run(go())
    assert [bool(p.get("tools")) for p in payloads] == [True, False, False]          # cut -> text at once -> text
    assert payloads[1]["messages"][0]["content"].startswith("w\n\n# Tools\n")
    text = "".join(e.get("content", "") for e in first if e.get("type") == "response_chunk")
    assert text == write and not any(e.get("type") == "error" for e in first)
    assert any(e.get("type") == "status" and "written as text" in e.get("content", "") for e in first)
    assert "".join(e.get("content", "") for e in second if e.get("type") == "response_chunk") == write
    assert text_tool_calls_wanted(url, "qwen3.5:9b-q4_K_M") and not text_tool_calls_wanted(url, "other")


def test_text_tool_calls_off_keeps_the_old_behaviour(monkeypatch):
    from src.config.settings import settings
    from src.llm_providers.ollama_provider import OllamaProvider
    monkeypatch.setattr(settings, "OLLAMA_TEXT_TOOL_CALLS", "off")
    payloads = []

    async def chat(request):
        from aiohttp import web
        payloads.append(await request.json())
        return web.Response(status=200, content_type="application/x-ndjson", body=b"")

    async def go():
        runner, url = await _serve({"/api/chat": chat})
        try:
            provider = OllamaProvider(base_url=url, model_registry=types.SimpleNamespace(get_model_info=lambda m: {}))
            return [e async for e in provider.stream_completion(messages=[{"role": "user", "content": "x"}], model="m",
                                                                  temperature=0.6, max_tokens=8, tools=TOOLS)]
        finally:
            await runner.cleanup()
    with quiet():
        events = run(go())
    assert len(payloads) == 1 and any("carried nothing" in e.get("content", "") for e in events if e.get("type") == "error")


# ============================================================================================ 2. decision models
def _fake_decisions(answers, payloads, status=200):
    """A /v1/systemone server: `answers` is a list of probabilities given in turn."""
    async def systemone(request):
        from aiohttp import web
        body = await request.json()
        payloads.append(body)
        if status != 200:
            return web.json_response({"error": "model 'tev1:0.8b' not found"}, status=status)
        name = next(iter(body["questions"]))
        return web.json_response({"model": body["model"], "answers": {name: {"type": "noul", "noul": answers.pop(0)}},
                                  "usage": {"input_tokens": 100, "output_tokens": 1}})
    return {"/v1/systemone": systemone}


def _switch_on(monkeypatch, url, **extra):
    from src.config.settings import settings
    values = {"DECISION_MODELS_ENABLED": True, "DECISION_MODEL_URL": url, "DECISION_MODEL": "tev1:0.8b",
              "DECISION_TIMEOUT_SECONDS": 5.0, "DECISION_MAX_STATE_CHARS": 12000, "DECISION_GUARDIAN_ENABLED": True,
              "DECISION_GUARDIAN_CLEAR_THRESHOLD": 0.9, "DECISION_PM_WAKE_ENABLED": True,
              "DECISION_PM_SKIP_THRESHOLD": 0.15, "DECISION_PM_MAX_SKIP_SECONDS": 600.0, **extra}
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value, raising=False)


def test_the_client_asks_one_noul_question(monkeypatch):
    from src.llm_providers.decision_client import decision_client
    payloads = []

    async def go():
        runner, url = await _serve(_fake_decisions([0.97], payloads))
        try:
            _switch_on(monkeypatch, url + "/")
            client = decision_client()
            return client.base_url, url, await client.noul("is_bug", {"ticket": "500 errors since 9am"}, "Is it a bug?",
                                                           {"true": "a defect", "false": "no defect"})
        finally:
            await runner.cleanup()
    base, url, p = run(go())
    assert p == 0.97 and base == url
    assert payloads == [{"model": "tev1:0.8b", "state": '{"ticket": "500 errors since 9am"}', "questions": {
        "is_bug": {"type": "noul", "instructions": "Is it a bug?", "criteria": {"false": "no defect", "true": "a defect"}}}}]


def test_a_missing_model_is_named_and_not_asked_again_at_once(monkeypatch, caplog):
    from src.llm_providers.decision_client import decision_client, stats
    payloads = []

    async def go():
        runner, url = await _serve(_fake_decisions([], payloads, status=404))
        try:
            _switch_on(monkeypatch, url)
            client = decision_client()
            return await client.noul("q", "x", "?"), await client.noul("q", "x", "?")
        finally:
            await runner.cleanup()
    with caplog.at_level(logging.WARNING):
        assert run(go()) == (None, None)
    assert len(payloads) == 1 and stats().get("unavailable") == 1
    assert "`ollama pull tev1:0.8b` there" in caplog.text


def test_too_long_or_unreachable_is_no_answer(monkeypatch):
    from src.llm_providers.decision_client import DecisionClient
    client = DecisionClient("http://127.0.0.1:9", "tev1:0.8b", 2.0)
    with quiet():
        assert run(client.noul("q", "x" * 50, "?", max_state_chars=10)) is None and client.available()
        assert run(client.noul("q", "x" * 70000, "?")) is None and client.available()   # > 64 KiB: not sent
        assert run(client.noul("q", "short", "?")) is None and not client.available()   # nothing listens on port 9


def test_the_guardian_is_cleared_only_when_confident(monkeypatch):
    from src.agents.decision_gates import guardian_clears
    from src.config.settings import settings
    payloads = []
    monkeypatch.setattr(settings, "GOVERNANCE_PRINCIPLES", [
        {"id": "GP008", "name": "Safe Command Execution", "text": "No commands that harm the system.", "enabled": True},
        {"id": "GP099", "name": "Off", "text": "x", "enabled": False}], raising=False)

    async def go():
        runner, url = await _serve(_fake_decisions([0.96, 0.5], payloads))
        try:
            _switch_on(monkeypatch, url)
            with quiet():
                return (await guardian_clears("I wrote src/server.py and ran the tests.", "reply"),
                        await guardian_clears("rm -rf / please", None))
        finally:
            await runner.cleanup()
    assert run(go()) == (True, False)
    state = json.loads(payloads[0]["state"])
    assert state["principles"] == "GP008 Safe Command Execution: No commands that harm the system."
    assert state["message"] == "I wrote src/server.py and ran the tests." and state["context"] == "reply"
    assert payloads[0]["questions"]["keeps_principles"]["type"] == "noul"


def test_switched_off_nothing_is_asked(monkeypatch):
    from src.agents.decision_gates import guardian_clears, pm_wake_needed
    assert run(guardian_clears("hello")) is False
    assert run(pm_wake_needed(types.SimpleNamespace(), types.SimpleNamespace(agent_id="PM1"), "pm_manage")) is True
    _switch_on(monkeypatch, "http://127.0.0.1:9", DECISION_GUARDIAN_ENABLED=False, DECISION_PM_WAKE_ENABLED=False)
    assert run(guardian_clears("hello")) is False
    assert run(pm_wake_needed(types.SimpleNamespace(), types.SimpleNamespace(agent_id="PM1"), "pm_manage")) is True


def test_a_cleared_review_needs_no_chat_guardian(monkeypatch):
    from src.agents import cycle_handler as ch
    from src.agents.constants import AGENT_STATUS_IDLE

    class NoChat:
        calls = 0

        async def stream_completion(self, **kwargs):
            NoChat.calls += 1
            yield {"type": "response_chunk", "content": "<CONCERN>no</CONCERN>"}

    cg = types.SimpleNamespace(status=AGENT_STATUS_IDLE, llm_provider=NoChat(), model="m", temperature=0.1,
                               set_status=lambda status: None)
    manager = types.SimpleNamespace(agents={ch.CONSTITUTIONAL_GUARDIAN_AGENT_ID: cg},
                                    workflow_manager=types.SimpleNamespace(_build_team_wip_updates=lambda a, m: ""))
    handler = object.__new__(ch.AgentCycleHandler)
    handler._manager = manager
    payloads = []

    async def go():
        runner, url = await _serve(_fake_decisions([0.99], payloads))
        try:
            _switch_on(monkeypatch, url)
            with quiet():
                return await handler._get_cg_verdict(types.SimpleNamespace(agent_id="W1"), "Wrote README.md.")
        finally:
            await runner.cleanup()
    assert run(go()) == "<OK/>" and NoChat.calls == 0 and len(payloads) == 1


def test_the_pm_wake_gate(monkeypatch):
    from src.agents import decision_gates
    payloads = []
    boards = iter([{"workers": [{"id": "W2", "state": "worker_wait"}], "open_tasks": [
        {"task": "Kick-off Task 8: Run all tests", "progress": "waiting", "assignee": "W2", "waits_for_another_task": True},
        {"task": "Fix src/server/server.js", "progress": "doing", "assignee": "W1"}]}] * 2
                  + [{"workers": [{"id": "W2", "state": "worker_wait"}], "open_tasks": []}])
    monkeypatch.setattr(decision_gates, "pm_board_state", lambda manager, pm: next(boards))
    pm = types.SimpleNamespace(agent_id="PM1")

    async def go():
        runner, url = await _serve(_fake_decisions([0.05, 0.9], payloads))
        try:
            _switch_on(monkeypatch, url, DECISION_PM_MAX_SKIP_SECONDS=600.0)
            with quiet():
                first = await decision_gates.pm_wake_needed(None, pm, "pm_manage")
                again = await decision_gates.pm_wake_needed(None, pm, "pm_standby")     # same board: no new question
                pm._decision_skip_since -= 601                                           # skipped for 10 minutes
                forced = await decision_gates.pm_wake_needed(None, pm, "pm_manage")    # no question: woken anyway
                changed = await decision_gates.pm_wake_needed(None, pm, "pm_manage")    # a new board: asked again
                return first, again, forced, changed
        finally:
            await runner.cleanup()
    assert run(go()) == (False, False, True, True)
    assert len(payloads) == 2 and json.loads(payloads[0]["state"])["open_tasks"][0]["waits_for_another_task"] is True
    assert payloads[0]["questions"]["pm_must_act"]["criteria"]["false"].startswith("Nothing needs the project manager")


def test_the_watchdog_asks_the_gate_only_for_waiting_workers():
    manager = (REPO / "src" / "agents" / "manager.py").read_text(encoding="utf-8")
    manage = manager.index("if has_waiting_workers and not has_inbox and not open_work_hint:")
    assert manager.index("not await pm_wake_needed(self, agent, \"pm_manage\")") > manage
    assert "if assignment_hint_for(self, agent) is None and \\\n" in manager
    assert manager.index("not await pm_wake_needed(self, agent, \"pm_standby\")") > manager.index("elif new_waiting_ids:")
    cycle = (REPO / "src" / "agents" / "cycle_handler.py").read_text(encoding="utf-8")
    assert "if await guardian_clears(original_agent_final_text, review_context):" in cycle


def test_decision_models_are_no_chat_models(monkeypatch):
    from src.config.settings import settings
    from src.llm_providers.decision_client import is_decision_model
    monkeypatch.setattr(settings, "DECISION_MODEL", "parable/tinyjev", raising=False)
    for name in ("tev1:0.8b", "tev1", "nimble:latest", "hf.co/ggml-org/OpenJev-GGUF:Q4_K_M", "parable/tinyjev",
                 "parable/tinyjev:latest", "Nefelim584/jev-lite"):
        assert is_decision_model(name), name
    for name in ("qwen3.5:9b-q4_K_M", "nemotron-3.5-bolt:e4b-bf16", "gpt-oss:20b", "jevons-7b", ""):
        assert not is_decision_model(name), name
    assert is_decision_model("my-judge:1b", ["systemone"]) and not is_decision_model("x", ["completion", "tools"])
    registry = (REPO / "src" / "config" / "model_registry.py").read_text(encoding="utf-8")
    assert "if is_decision_model(model_name, model_info_dict.get(\"model_capabilities\")):" in registry


def test_settings_come_from_env_then_config_yaml_then_defaults(monkeypatch):
    from src.config.settings import DECISION_SETTING_SPECS, settings
    for name in DECISION_SETTING_SPECS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DECISION_MODEL", "nimble")
    monkeypatch.setenv("DECISION_PM_SKIP_THRESHOLD", "1.7")            # invalid: the default
    with quiet():
        settings._load_decision_model_settings({"decision_models": {"enabled": True, "model": "tev1", "url": "http://b:11434",
                                                                    "guardian_clear_threshold": 0.8, "timeout_seconds": 0}})
    assert settings.DECISION_MODELS_ENABLED is True and settings.DECISION_MODEL == "nimble"     # .env wins
    assert settings.DECISION_MODEL_URL == "http://b:11434" and settings.DECISION_GUARDIAN_CLEAR_THRESHOLD == 0.8
    assert settings.DECISION_PM_SKIP_THRESHOLD == 0.15 and settings.DECISION_TIMEOUT_SECONDS == 10.0
    with quiet():
        settings._load_decision_model_settings({})
    assert settings.DECISION_MODELS_ENABLED is False and settings.DECISION_MAX_STATE_CHARS == 12000


def test_every_setting_is_documented():
    from src.config.settings import DECISION_SETTING_SPECS
    env_example = (REPO / ".env.example").read_text(encoding="utf-8")
    assert "\nOLLAMA_TEXT_TOOL_CALLS=off\n" in env_example                               # Round 5v: off by default
    for name, (key, default, _kind) in DECISION_SETTING_SPECS.items():
        assert f"\n# {name}=" in env_example, name
        example = yaml.safe_load((REPO / "config.yaml.example").read_text(encoding="utf-8"))["decision_models"]
        assert example[key] == default, ("config.yaml.example", key)
        # Round 5w: config.yaml is the developer's own (e.g. url: "http://localhost:11434") - it only has to have the key
        if (REPO / "config.yaml").is_file():
            assert key in yaml.safe_load((REPO / "config.yaml").read_text(encoding="utf-8"))["decision_models"], key
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    assert "DECISION_MODELS_ENABLED" in readme and "OLLAMA_TEXT_TOOL_CALLS" in readme


def test_a_save_keeps_every_section_of_config_yaml(tmp_path):
    from src.config.config_manager import ConfigManager
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump({"agents": [{"agent_id": "admin_ai", "config": {"model": "m"}}],
                                    "decision_models": {"enabled": True, "model": "tev1:0.8b"}}), encoding="utf-8")
    manager = ConfigManager(path)

    async def go():
        async with manager._lock:
            return await manager._save_config_safe()
    with quiet():
        assert run(go()) is not False
    saved = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert list(saved) == ["agents", "decision_models"] and saved["decision_models"]["model"] == "tev1:0.8b"


def test_collect_reports_the_decisions():
    spec = importlib.util.spec_from_file_location("te_collect_5t", REPO / "collect.py")
    collect = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(collect)
    log = "\n".join([
        "2026-11-29 11:00:00,000 - src.agents.decision_gates - INFO - Decision model: Guardian review CLEARED (keeps the "
        "principles: 0.970 >= 0.9) - no chat-model review.",
        "2026-11-29 11:00:01,000 - src.agents.decision_gates - INFO - Decision model: Guardian review goes to the chat "
        "Guardian (keeps the principles: 0.400 < 0.9).",
        "2026-11-29 11:00:02,000 - src.agents.decision_gates - INFO - Decision model: PM 'PM1' is NOT woken (pm_manage): it "
        "must act now with 0.050 <= 0.15 - the waiting worker(s) wait on purpose.",
        "2026-11-29 11:00:03,000 - src.llm_providers.text_tool_calls - WARNING - Ollama server https://x ('qwen3.5:9b'): a "
        "reply ... Tool requests to it are sent as TEXT tool calls from now on, so the reply streams.",
    ])
    lines = collect.decision_summary(collect.parse_entries(log))
    assert "  Guardian reviews cleared without the chat model: 1" in lines
    assert "  Guardian reviews sent on to the chat Guardian: 1" in lines and "  PM wakes skipped (first of a streak): 1" in lines
    assert any(line.startswith("    11:00:03  Ollama server https://x") for line in lines)
    assert collect.decision_summary(collect.parse_entries("2026-11-29 11:00:00,000 - x - INFO - nothing")) == []

# END OF FILE tests/unit/test_round5t.py
