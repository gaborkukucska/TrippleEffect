# START OF FILE tests/unit/test_round5u.py
"""
Round 5u: the run of 2026-11-29 22:09 - 2026-11-30 06:32 (WiFi_Snake_Multiplayer, qwen3.5:4b on one laptop, tev1:0.8b on
the same Ollama), which then waited 8 h 14 min for the user.

1. `kill -9 140584` - the pid the framework itself had named as the project's old copy holding port 8081 - was refused as
   "every process of the group / of the user (`kill -9`)": the signal -9 was read as a target. The PM's next advice was
   sudo, the Guardian's critical concern went to the user, and the whole system paused.
2. A background start blocked by an older copy of the project's program that runs OLD code now stops that copy (as the run
   check does); a copy that runs the current code is named as the running program.
3. All 49 decision-model requests timed out on the chat model's own server: after DECISION_MAX_FAILURES failures in a row
   decision models are off for the run, and a shared server is named.
4. "[Ollama Error]: XML syntax error on line N: unexpected EOF" (Ollama could not read the tool call itself): the request
   is asked again with the tools as text.
5. Notices about an earlier unusable reply stayed in the history for 17 more requests: they go once a reply works.
6. collect.py v2.14 names every time the whole system waited for the user.
"""
import asyncio
import importlib.util
import json
import logging
import os
import socket
import subprocess
import sys
import time
import types
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

import src.agents  # noqa: F401 - resolves pre-existing circular import order

REPO = Path(__file__).resolve().parents[2]
needs_proc = pytest.mark.skipif(not Path("/proc/self/cwd").exists(), reason="Linux /proc needed")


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


# ============================================================================================ 1. kill's signal
def test_the_signal_of_kill_is_no_target():
    from src.utils.kill_guard import kill_targets
    assert kill_targets(["kill", "-9", "140584"]) == [140584]                     # 2026-11-30 06:17 / 06:27
    assert kill_targets(["kill", "-KILL", "5", "6"]) == [5, 6]
    assert kill_targets(["kill", "-SIGTERM", "7"]) == [7]
    assert kill_targets(["kill", "-s", "KILL", "8"]) == [8]
    assert kill_targets(["kill", "-n", "9", "10"]) == [10]
    assert kill_targets(["kill", "--signal", "TERM", "11"]) == [11]
    assert kill_targets(["kill", "-1", "1234"]) == [1234]                          # -1 first: SIGHUP
    assert kill_targets(["kill", "12"]) == [12]
    assert kill_targets(["kill", "-l"]) == [] and kill_targets(["kill", "-L", "9"]) == []
    # still every process / a whole group
    assert kill_targets(["kill", "-9", "-1"]) == [-1]
    assert kill_targets(["kill", "--", "-1234"]) == [-1234]
    assert kill_targets(["kill", "0"]) == [0]
    assert kill_targets(["kill", "-TERM", "--", "-1"]) == [-1]


@pytest.fixture
def own_process(tmp_path):
    workspace = tmp_path / "shared_workspace"
    workspace.mkdir()
    process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=workspace,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    yield workspace, process
    if process.poll() is None:
        process.kill()
    process.wait()


@needs_proc
def test_kill_9_of_the_projects_own_process_runs(own_process):
    from src.utils.kill_guard import kill_guard_problem
    workspace, process = own_process
    for command in (f"kill -9 {process.pid}", f"kill -9 {process.pid} && sleep 1 && python src/server.py &",
                    f"kill -s KILL {process.pid}", f"kill -KILL {process.pid}"):
        assert kill_guard_problem(command, workspace) is None, command
    assert "every process of the group / of the user (`kill -1`)" in kill_guard_problem("kill -9 -1", workspace)
    framework = kill_guard_problem(f"kill -9 {os.getpid()}", workspace)
    assert framework and "TrippleEffect ITSELF" in framework and "kill -9`)" not in framework


# ============================================================================================ 2. an older copy holds the port
def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture
def running_copy(tmp_path):
    """The project's server started by the framework's shells (TE_SANDBOX=1, own process group), listening on its port."""
    from src.utils.orphans import framework_identity
    workspace = tmp_path / "shared_workspace"
    (workspace / ".te_background").mkdir(parents=True)
    port = _free_port()
    (workspace / "server.py").write_text(
        "import socket, time\nPORT = %d\nserver = socket.socket()\nserver.setsockopt(socket.SOL_SOCKET, "
        "socket.SO_REUSEADDR, 1)\nserver.bind(('127.0.0.1', PORT))\nserver.listen()\ntime.sleep(60)\n" % port,
        encoding="utf-8")
    old = time.time() - 300
    os.utime(workspace / "server.py", (old, old))
    env = dict(os.environ, TE_SANDBOX="1", **framework_identity())
    process = subprocess.Popen([sys.executable, "server.py"], cwd=workspace, env=env, start_new_session=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)
    log_rel = ".te_background/bg_new.log"
    (workspace / log_rel).write_text(
        "Traceback (most recent call last):\n  File \"server.py\", line 5, in <module>\n"
        "OSError: [Errno 98] Address already in use\n", encoding="utf-8")
    yield workspace, port, process, log_rel
    if process.poll() is None:
        process.kill()
    process.wait()


@needs_proc
def test_a_copy_that_runs_old_code_is_stopped_at_the_next_start(running_copy):
    from src.tools.command_hints import background_start_note
    workspace, port, process, log_rel = running_copy
    time.sleep(1.5)
    os.utime(workspace / "server.py", None)                                          # the code changed after its start
    with quiet():
        note = run(background_start_note(workspace, log_rel, None, "python server.py &", wait=0))
    assert "the background process has already ENDED" in note
    assert "\nThe copy of the program started at " in note
    assert f"still held port {port} and ran the OLD code; the framework stopped it - the port is free now. Start the " \
           "program again now" in note, note
    assert "kill " not in note.split("ENDED")[1]
    process.wait(timeout=5)


@needs_proc
def test_a_copy_that_runs_the_current_code_is_the_running_program(running_copy):
    from src.tools.command_hints import background_start_note
    workspace, port, process, log_rel = running_copy
    with quiet():
        note = run(background_start_note(workspace, log_rel, None, "python server.py &", wait=0))
    assert f"Port {port} is held by a copy of THIS project's program that still runs (pid {process.pid}" in note, note
    assert "it runs the CURRENT code: the program IS running. Do not start it again" in note
    assert f"`curl -s http://localhost:{port}/`" in note and f"`kill {process.pid}`" in note
    assert process.poll() is None                                                    # left running


# ============================================================================================ 3. decision models give up
def _switch_on(monkeypatch, url, **extra):
    from src.config.settings import settings
    values = {"DECISION_MODELS_ENABLED": True, "DECISION_MODEL_URL": url, "DECISION_MODEL": "tev1:0.8b",
              "DECISION_TIMEOUT_SECONDS": 2.0, "DECISION_MAX_STATE_CHARS": 12000, "DECISION_GUARDIAN_ENABLED": True,
              "DECISION_GUARDIAN_CLEAR_THRESHOLD": 0.9, "DECISION_PM_WAKE_ENABLED": True,
              "DECISION_PM_SKIP_THRESHOLD": 0.15, "DECISION_PM_MAX_SKIP_SECONDS": 600.0, "DECISION_MAX_FAILURES": 3,
              **extra}
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value, raising=False)


def _ask_again(client):
    client._unavailable_until = 0.0                                                 # skip the 120 s wait


def test_decision_models_are_off_for_the_run_after_three_failures_in_a_row(monkeypatch, caplog):
    from src.llm_providers.decision_client import decision_client, stats
    _switch_on(monkeypatch, "http://127.0.0.1:9", OLLAMA_API_URLS=["http://127.0.0.1:9/"])
    with caplog.at_level(logging.INFO):
        client = decision_client()
        for _ in range(3):
            _ask_again(client)
            assert run(client.noul("q", "x", "?")) is None
    assert client.given_up and not client.available()
    _ask_again(client)
    assert not client.available() and stats().get("given_up") == 1 and stats().get("unavailable") == 3
    text = caplog.text
    assert "Decision models ON: 'tev1:0.8b' at http://127.0.0.1:9 (timeout 2 s, off for the run after 3 failures in a row)" in text
    assert "Decision model server http://127.0.0.1:9 is also the chat model's server." in text
    assert "(failure 1 of 3 in a row before decision models are switched off for this run)" in text
    assert "3 failures in a row (DECISION_MAX_FAILURES=3): decision models are OFF for the rest of this run" in text
    assert "is also the chat model's server: Ollama runs a second model only beside an idle first one" in text


def test_a_success_resets_the_count_and_zero_keeps_trying(monkeypatch):
    from src.llm_providers.decision_client import DecisionClient
    client = DecisionClient("http://127.0.0.1:9", "tev1:0.8b", 2.0, max_failures=2)
    with quiet():
        client._fail("timeout")
        client._failures_in_a_row = 0                                                # what an answer does
        _ask_again(client)
        client._fail("timeout")
        assert not client.given_up
        client._fail("timeout")
        assert client.given_up
        forever = DecisionClient("http://127.0.0.1:9", "tev1:0.8b", 2.0, max_failures=0)
        for _ in range(10):
            forever._fail("timeout")
        _ask_again(forever)
        assert not forever.given_up and forever.available()


def test_an_answer_resets_the_failures(monkeypatch):
    from aiohttp import web
    from src.llm_providers.decision_client import decision_client
    calls = []

    async def systemone(request):
        body = await request.json()
        calls.append(body)
        if len(calls) <= 2:
            return web.json_response({"error": "busy"}, status=503)
        return web.json_response({"answers": {"q": {"type": "noul", "noul": 0.5}}})

    async def go():
        app = web.Application()
        app.router.add_post("/v1/systemone", systemone)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        try:
            _switch_on(monkeypatch, url, OLLAMA_API_URLS=["http://192.168.1.5:11434"])
            client = decision_client()
            results = []
            for _ in range(5):
                _ask_again(client)
                results.append(await client.noul("q", "x", "?"))
            return client, results
        finally:
            await runner.cleanup()
    with quiet():
        client, results = run(go())
    assert results == [None, None, 0.5, 0.5, 0.5] and not client.given_up and client._failures_in_a_row == 0


def test_a_shared_server_is_compared_loosely(monkeypatch):
    from src.config.settings import settings
    from src.llm_providers.decision_client import shares_chat_server
    monkeypatch.setattr(settings, "OLLAMA_API_URLS", ["http://127.0.0.1:11434/"], raising=False)
    assert shares_chat_server("http://localhost:11434") and shares_chat_server("http://LOCALHOST:11434/v1")
    assert not shares_chat_server("http://localhost:11435") and not shares_chat_server("http://192.168.1.20:11434")
    monkeypatch.setattr(settings, "OLLAMA_API_URLS", [], raising=False)
    assert shares_chat_server("http://localhost:11434")                              # the local Ollama


def test_the_failure_limit_setting(monkeypatch):
    from src.config.settings import _decision_value, DECISION_SETTING_SPECS
    assert DECISION_SETTING_SPECS["DECISION_MAX_FAILURES"] == ("max_failures", 3, "limit")
    with quiet():
        assert _decision_value("DECISION_MAX_FAILURES", "0", 3, "limit") == 0
        assert _decision_value("DECISION_MAX_FAILURES", "5", 3, "limit") == 5
        assert _decision_value("DECISION_MAX_FAILURES", "-1", 3, "limit") == 3
        assert _decision_value("DECISION_MAX_FAILURES", "2.5", 3, "limit") == 3
    env_example = (REPO / ".env.example").read_text(encoding="utf-8")
    assert "\n# DECISION_MAX_FAILURES=3\n" in env_example
    for config in ("config.yaml", "config.yaml.example"):
        assert yaml.safe_load((REPO / config).read_text(encoding="utf-8"))["decision_models"]["max_failures"] == 3


# ============================================================================================ 4. a tool call Ollama could not read
TOOLS = [{"type": "function", "function": {"name": "file_system", "description": "Read and write project files.",
                                            "parameters": {"type": "object", "properties": {
                                                "action": {"type": "string"}, "filename": {"type": "string"},
                                                "content": {"type": "string"}}}}}]


def test_an_ollama_parse_error_is_recognised():
    from src.llm_providers.text_tool_calls import tool_parse_error
    error = {"type": "error", "content": "[Ollama Error]: XML syntax error on line 18: unexpected EOF"}
    assert tool_parse_error([error]) == error["content"]
    assert tool_parse_error([{"type": "status", "content": "x"}, error, {"type": "finish"}]) == error["content"]
    assert tool_parse_error([{"type": "error", "content": "[Ollama Error]: error parsing tool call: raw='{'"}])
    assert tool_parse_error([error, {"type": "response_chunk", "content": "text"}]) is None
    assert tool_parse_error([{"type": "error", "content": "[Ollama Error]: model requires more system memory"}]) is None
    assert tool_parse_error([]) is None


def test_a_tool_call_ollama_could_not_read_is_asked_again_as_text():
    from aiohttp import web
    from src.llm_providers.ollama_provider import OllamaProvider
    from src.llm_providers.text_tool_calls import text_tool_calls_wanted
    payloads = []
    write = ('<tool_call>\n<function=file_system>\n<parameter=action>\nwrite\n</parameter>\n<parameter=content>\n'
             '<p class="score">0</p>\n</parameter>\n</function>\n</tool_call>')

    async def chat(request):
        body = await request.json()
        payloads.append(body)
        if body.get("tools"):                                         # 2026-11-30 00:00:04 - 00:01:51, four in a row
            return web.Response(status=200, content_type="application/x-ndjson",
                                body=(json.dumps({"error": "XML syntax error on line 18: unexpected EOF"}) + "\n").encode())
        lines = [json.dumps({"message": {"role": "assistant", "content": write}, "done": False}),
                 json.dumps({"message": {"role": "assistant", "content": ""}, "done": True, "done_reason": "stop",
                             "prompt_eval_count": 10, "eval_count": 30})]
        return web.Response(status=200, content_type="application/x-ndjson", body=("\n".join(lines) + "\n").encode())

    registry = types.SimpleNamespace(get_model_info=lambda model: {"model_capabilities": ["completion", "tools"]})
    history = [{"role": "system", "content": "w"}, {"role": "user", "content": "write public/index.html"}]

    async def go():
        app = web.Application()
        app.router.add_post("/api/chat", chat)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        try:
            provider = OllamaProvider(base_url=url, model_registry=registry)
            events = [e async for e in provider.stream_completion(messages=history, model="qwen3.5:4b-q4_K_M",
                                                                    temperature=0.1, max_tokens=64, tools=TOOLS)]
            return url, events
        finally:
            await runner.cleanup()
    with quiet():
        url, events = run(go())
    assert [bool(p.get("tools")) for p in payloads] == [True, False]
    assert payloads[1]["messages"][0]["content"].startswith("w\n\n# Tools\n")
    assert "".join(e.get("content", "") for e in events if e.get("type") == "response_chunk") == write
    assert not any(e.get("type") == "error" for e in events)
    assert any(e.get("type") == "status" and "could not read the tool call" in e.get("content", "") for e in events)
    assert not text_tool_calls_wanted(url, "qwen3.5:4b-q4_K_M")                     # only that request


# ============================================================================================ 5. stale notices
def test_notices_about_earlier_unusable_replies_leave_the_history():
    from src.agents.core import drop_stale_reply_notices
    notices = [
        "[Framework Notice]: Your last reply was unusable (4 time(s) in a row), so NOTHING was executed or saved: ...",
        "[Framework Notice]: Your last reply was CUT OFF at 4096 tokens before your tool call was complete ...",
        "[Framework Notice]: Your last reply THOUGHT until it reached 4096 tokens ...",
        "[Framework Notice]: Your last reply produced 300 output tokens but NOTHING arrived ...",
        "[Framework Notice]: Your last reply contained ONLY thinking: no tool call and no text ...",
        "[Framework Notice]: Your context window was FULL (49000 of 49152 tokens) ...",
    ]
    kept = [{"role": "system", "content": "worker prompt"}, {"role": "user", "content": "go"},
            {"role": "system", "content": "[Framework Watchdog Intervention]: You have been in ..."},
            {"role": "user", "content": "[Framework Notice]: Your last reply was unusable - quoted by the user"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]},
            {"role": "tool", "tool_call_id": "c1", "content": "ok"}]
    history = kept[:2] + [{"role": "system", "content": n} for n in notices] + kept[2:]
    agent = types.SimpleNamespace(agent_id="W1", message_history=history)
    with quiet():
        assert drop_stale_reply_notices(agent) == 6
    assert agent.message_history == kept and agent.message_history is history
    assert drop_stale_reply_notices(types.SimpleNamespace(agent_id="x")) == 0


# ============================================================================================ 6. collect.py
def _collect():
    spec = importlib.util.spec_from_file_location("te_collect_5u", REPO / "collect.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LOG = """2026-11-30 06:31:58,933 - src.agents.cg_escalation - WARNING - CGEscalation: concern 'cg_1' passed from 'admin_ai' to 'user' ('admin_ai' approved it, but it concerns critical principle(s) GP008 and was not revised).
2026-11-30 06:31:58,933 - src.agents.cg_escalation - WARNING - CGEscalation: SYSTEM PAUSED - the user decides concern 'cg_1' on PM1's message to W2.
2026-11-30 06:32:15,766 - src.agents.manager - INFO - Manager: cycle for agent 'W1' not started now: the system is paused while the user decides Constitutional Guardian concern 'cg_1'. It starts when this ends.
2026-11-30 07:02:00,000 - src.agents.core - INFO - Agent W1 starting processing via ollama-local. History length: 8. State: worker_work
2026-11-30 07:10:00,000 - src.agents.cg_escalation - WARNING - CGEscalation: SYSTEM PAUSED - the user decides concern 'cg_2' on admin_ai's reply.
2026-11-30 14:46:03,962 - src.agents.manager - INFO - Manager: cycle for agent 'W2' not started now: the system is paused.
2026-11-30 14:46:03,963 - src.llm_providers.decision_client - WARNING - Decision model: 'tev1:0.8b' at http://localhost:11434 not usable (no answer within 10 s (DECISION_TIMEOUT_SECONDS)) - 3 failures in a row (DECISION_MAX_FAILURES=3): decision models are OFF for the rest of this run; the chat model decides.
2026-11-30 14:46:03,964 - src.llm_providers.decision_client - WARNING - Decision model server http://localhost:11434 is also the chat model's server. Ollama runs ...
2026-11-30 14:46:03,965 - src.llm_providers.ollama_provider - WARNING - OllamaProvider: 'qwen3.5:4b-q4_K_M' at http://localhost:11434: Ollama could not read the tool call of the reply ([Ollama Error]: XML syntax error on line 18: unexpected EOF); asking again with the tool calls written as text.
"""


def test_collect_names_every_wait_for_the_user_and_the_new_lines():
    collect = _collect()
    entries = collect.parse_entries(LOG)
    assert collect.user_pauses(entries) == [
        "06:31:58  concern 'cg_1' on PM1's message to W2: the system waited 30 min for the user",
        "07:10:00  concern 'cg_2' on admin_ai's reply: STILL waiting for the user when the log ends (7 h 36 min - nothing "
        "ran in that time)"]
    lines = collect.decision_summary(entries)
    assert "  decision models switched OFF for the run (too many failures in a row): 1" in lines
    assert "  decision server is also the chat model's server: 1" in lines
    assert "  tool calls Ollama could not read, asked again as text: 1" in lines
    assert "  decision server not usable: 1" in lines

# END OF FILE tests/unit/test_round5u.py
