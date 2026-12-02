# START OF FILE tests/unit/test_round6c.py
"""
Round 6c (run of 2026-12-02 11:47-12:08, Round 6b; the Admin AI opened the finished Laptop_Snake_Multiplayer):

* 11:50:51 admin_ai ran the server without ' &'; the framework stopped it after 30 s, its output said "Server running at
  http://0.0.0.0:9090/", and at 11:51:27 admin_ai told the user it was running - nothing was;
* 11:55:43 "There is nothing at http://0.0.0.0:9090/": admin_ai marked the message read (it left the history), restarted
  the server and went to admin_conversation without a word - Round 6b's check saw no pending message;
* 11:47-11:48 three 429 rate-limit cycles counted as "3 consecutive empty responses" (the Guardian cleared admin_ai's context);
* 11:51:29 opening the session sent PM1 into a new audit of the finished project (17 minutes on the laptop's model).
"""
import asyncio
import inspect
import json
import socket
import types
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.agents.constants import ADMIN_STATE_STANDBY, AGENT_TYPE_ADMIN
from src.agents.user_answer import WAITING_ATTR, after_silent_turn, pending_for, user_message

NOTHING_THERE = "There is nothing at `http://0.0.0.0:9090/`."
CALL = {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]}


def run(coro):
    return asyncio.run(coro)


def _read(message):
    # Round 6d: a typed message's id is 'user_message_id' (Round 6c's runs gave it a 'message_id' that could be marked read)
    message_id = message.get("message_id") or message["user_message_id"]
    return {"role": "tool", "name": "mark_message_read", "content": (
        f"Message '{message_id}' marked as read. If it asks for an answer or an action (e.g. to tell the user "
        f"something), do that NOW, in your next step: the message leaves your history after it.\n[action]: mark_read\n"
        f"[message_id]: {message_id}")}


def _admin(history, waiting=None):
    agent = SimpleNamespace(agent_id="admin_ai", agent_type=AGENT_TYPE_ADMIN, state=ADMIN_STATE_STANDBY, status="processing",
                            message_history=history, set_status=lambda s, **k: None)
    setattr(agent, WAITING_ATTR, waiting)
    return agent


# ============================================================================================ a message marked read is still pending
def _after_1156(answered=False):
    """admin_ai's history at 11:56:28: the user's message is gone, its mark_message_read result stands where it was."""
    earlier = user_message("Hello again :) Please start the game we have just built and give me the URL.")
    delivered = {"role": "tool", "name": "send_message", "content": "[Delivered to the user]: your message is shown."}
    ask = user_message(NOTHING_THERE)
    history = [{"role": "system", "content": "sys"}, CALL, _read(earlier), CALL, delivered, CALL, _read(ask),
               CALL, {"role": "tool", "name": "command_executor", "content": "Command started in the background ..."},
               CALL, {"role": "tool", "name": "file_system", "content": "1: Server running at http://0.0.0.0:9090/"},
               {"role": "system", "content": "[Framework Record]: request_state received - transitioning to 'admin_conversation'."}]
    if answered:
        history.append({"role": "assistant", "content": "It runs now: http://localhost:9090"})
    return _admin(history, ask), ask


def test_a_message_marked_read_is_still_pending():
    agent, ask = _after_1156()
    assert pending_for(agent) is ask
    manager = SimpleNamespace(send_to_ui=AsyncMock())
    assert run(after_silent_turn(manager, agent)) == "nudged"
    assert agent.message_history[-1]["content"].startswith(
        "[Framework Note]: Your turn ended without an answer to the user's message: \"There is nothing at")
    assert run(after_silent_turn(manager, agent)) == "told_user"
    notice = manager.send_to_ui.await_args.args[0]["content"]
    assert "\"There is nothing at `http://0.0.0.0:9090/`.\" (2 tool call(s))." in notice


def test_an_answered_message_is_forgotten():
    agent, _ = _after_1156(answered=True)
    assert pending_for(agent) is None and getattr(agent, WAITING_ATTR) is None
    earlier = user_message("hi")
    agent = _admin([CALL, _read(earlier), CALL, {"role": "tool", "name": "send_message",
                                                  "content": "[Delivered to the user]: shown."}], earlier)
    assert pending_for(agent) is None


def test_a_message_still_in_the_history_works_as_before():
    ask = user_message(NOTHING_THERE)
    agent = _admin([ask, CALL, {"role": "tool", "name": "file_system", "content": "x"}], ask)
    assert pending_for(agent) is ask
    agent = _admin([ask, CALL, {"role": "tool", "name": "file_system", "content": "x"}])   # nothing kept: Round 6b
    assert pending_for(agent) is ask


def test_the_scheduler_gives_the_turn_of_1156_one_more_turn():
    from src.agents.cycle_components.next_step_scheduler import NextStepScheduler
    agent, _ = _after_1156()
    manager = MagicMock()
    manager.schedule_cycle = AsyncMock(return_value=MagicMock())
    manager.send_to_ui = AsyncMock()
    manager.current_session_db_id = None
    context = SimpleNamespace(
        agent=agent, all_tool_results=[], tool_results_in_history=True, trigger_failover=False,
        needs_reactivation_after_cycle=False, is_retryable_error_type=False, retry_count=0, max_retries_for_cycle=3,
        cycle_completed_successfully=True, executed_tool_successfully_this_cycle=False, action_taken_this_cycle=True,
        state_change_requested_this_cycle=True, current_model_key_for_tracking="m", last_error_content="",
        last_error_obj=None, plan_submitted_this_cycle=False, thought_produced_this_cycle=False)
    run(NextStepScheduler(manager).schedule_next_step(context))
    manager.schedule_cycle.assert_awaited_once()


def test_the_watchdog_knows_the_user_waits():
    from src.agents.cycle_handler import admin_user_waiting_note
    agent, _ = _after_1156()
    note = admin_user_waiting_note(agent)                                      # 11:56:06 it said "request admin_standby"
    assert note.startswith("[Framework Watchdog Intervention]: The user is still waiting for your answer to: \"There is")


def test_the_manager_keeps_the_typed_message_on_the_admin_ai():
    source = inspect.getsource(__import__("src.agents.manager", fromlist=["x"]).AgentManager.handle_user_message)
    assert "setattr(admin_agent, WAITING_ATTR, typed)" in source and "message_history.append(typed)" in source


# ============================================================================================ the address given to the user
def _free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_local_addresses_are_found():
    from src.agents.address_check import local_addresses
    text = ("**URL to test:** `http://localhost:9090` or `http://0.0.0.0:9090`, from a phone "
            "`http://<YOUR_LAPTOP_IP>:9090`, docs at https://example.com:8443/x, http://127.0.0.1:3000/state.")
    assert local_addresses(text) == [("http://localhost:9090", 9090), ("http://127.0.0.1:3000/state", 3000)]
    assert local_addresses("open http://localhost/ or http://192.168.1.5:9090") == []


def test_an_address_nothing_answers_on_is_not_given_to_the_user():
    from src.agents.address_check import dead_address_note
    port = _free_port()
    agent = SimpleNamespace(agent_id="admin_ai")
    text = f"🎮 The game is running! URL to test: `http://localhost:{port}`"
    note = run(dead_address_note(agent, text))
    assert note.startswith(f"[Framework Check]: Your message was NOT shown to the user. It gives the address "
                           f"http://localhost:{port}, but nothing answers on port {port} on this computer right now")
    assert run(dead_address_note(agent, text)) is None          # told once: sent again, it is shown

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    try:
        live = server.getsockname()[1]
        assert run(dead_address_note(SimpleNamespace(agent_id="admin_ai"), f"Open http://0.0.0.0:{live}/")) is None
    finally:
        server.close()
    assert run(dead_address_note(SimpleNamespace(agent_id="admin_ai"), "No address here.")) is None


def test_send_message_to_the_user_checks_the_address():
    from src.agents.interaction_handler import AgentInteractionHandler
    port = _free_port()
    manager = SimpleNamespace(send_to_ui=AsyncMock(), agents={}, cg_escalation=None, cycle_handler=None)
    handler = AgentInteractionHandler(manager)
    agent = SimpleNamespace(agent_id="admin_ai")
    result = run(handler._deliver_admin_message_to_user(agent, f"It is running at http://localhost:{port} 🐍"))
    assert result["status"] == "error" and result["message"].startswith("[Framework Check]: Your message was NOT shown")
    manager.send_to_ui.assert_not_awaited()
    again = run(handler._deliver_admin_message_to_user(agent, f"It is running at http://localhost:{port} 🐍"))
    assert again["status"] != "error" and manager.send_to_ui.await_args.args[0]["type"] == "final_response"


def test_a_reply_text_is_checked_too():
    from src.agents import cycle_handler
    source = inspect.getsource(cycle_handler)
    assert "address_note = await dead_address_note(agent, visible_reply)" in source


# ============================================================================================ a stopped command says so
def test_a_stopped_server_is_named_as_stopped(tmp_path, monkeypatch):
    import src.tools.command_executor as ce

    async def fake_run(command, cwd, timeout, tool_name=None, agent_id=None):
        return types.SimpleNamespace(status="timeout", returncode=None, message="", background_log=None, cpu_busy=0.0,
                                     stdout="Server running at http://0.0.0.0:9090/\nEndpoints:\n  GET  /state\n",
                                     stderr="", stdout_truncated=False, stderr_truncated=False)
    monkeypatch.setattr(ce, "run_sandboxed", fake_run)
    answer = run(ce.CommandExecutionTool().execute(agent_id="admin_ai", agent_sandbox_path=tmp_path, scope="private",
                                                   action="run_command", command="python -m src.server.server", timeout=30))
    assert answer["message"].startswith("Command execution timed out after 30 seconds and its process group was terminated: "
                                        "it is NOT running now - nothing it started is left running. Its output shows it "
                                        "was serving (http://0.0.0.0:9090/): that program was stopped with it.")
    assert "end the command with ' &'" in answer["message"]


# ============================================================================================ rate limits are no empty replies
def test_a_rate_limited_cycle_is_not_an_empty_reply():
    from src.agents import cycle_handler
    source = inspect.getsource(cycle_handler.AgentCycleHandler._run_cycle_internal)
    assert "if not context.is_provider_level_error and not context.is_key_related_error:" in source


# ============================================================================================ the audit survives save and load
def _state():
    return SimpleNamespace(teams={}, agent_to_team={}, clear_state=MagicMock(), load_state=MagicMock(),
                           get_agent_team=lambda a: None)


def _pm(audited_at=None):
    pm = SimpleNamespace(agent_id="PM1", agent_type="pm", message_history=[{"role": "system", "content": "pm"}],
                         state="pm_standby", status="idle", agent_config={"config": {"model": "m"}})
    if audited_at is not None:
        pm._audited_at = audited_at
    pm.set_state = lambda s: setattr(pm, "state", s)
    pm.set_status = lambda s: setattr(pm, "status", s)
    pm.clear_history = lambda: setattr(pm, "message_history", [])
    return pm


def test_the_time_of_the_last_audit_is_saved_and_loaded(tmp_path, monkeypatch):
    from src.agents import agent_lifecycle
    from src.agents.session_manager import SessionManager
    from src.config.settings import settings
    monkeypatch.setattr(settings, "PROJECTS_BASE_DIR", tmp_path)
    (tmp_path / "Snake" / "s1").mkdir(parents=True)
    manager = SimpleNamespace(agents={"PM1": _pm(1796172000.0)}, bootstrap_agents=[], push_agent_status_update=AsyncMock(),
                              send_to_ui=AsyncMock())
    ok, _ = run(SessionManager(manager, _state()).save_session("Snake", "s1"))
    data = json.loads((tmp_path / "Snake" / "s1" / "agent_session_data.json").read_text())
    assert ok and data["agent_audited_at"] == {"PM1": 1796172000.0}

    async def recreate(mgr, agent_id_requested, **kwargs):
        mgr.agents[agent_id_requested] = _pm()
        return True, "created", agent_id_requested
    monkeypatch.setattr(agent_lifecycle, "_create_agent_internal", recreate)
    manager.agents = {}
    ok, _ = run(SessionManager(manager, _state()).load_session("Snake", "s1"))
    assert ok and manager.agents["PM1"]._audited_at == 1796172000.0

    del data["agent_audited_at"]                                         # a file saved before Round 6c
    (tmp_path / "Snake" / "s1" / "agent_session_data.json").write_text(json.dumps(data))
    manager.agents = {}
    run(SessionManager(manager, _state()).load_session("Snake", "s1"))
    assert manager.agents["PM1"]._audited_at == data["timestamp"]       # finished before the save: audited

    data["agent_audited_at"] = {}                                        # saved, never audited: an audit is due
    (tmp_path / "Snake" / "s1" / "agent_session_data.json").write_text(json.dumps(data))
    manager.agents = {}
    run(SessionManager(manager, _state()).load_session("Snake", "s1"))
    assert not hasattr(manager.agents["PM1"], "_audited_at")

# END OF FILE tests/unit/test_round6c.py
