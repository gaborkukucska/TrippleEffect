# START OF FILE tests/unit/test_round6b.py
"""
Round 6b: the Admin AI opens a saved project session, and the user's message never ends in silence.

2026-12-02 10:19-10:25 (after a restart; nemotron-3.5-lightning via OpenRouter): the user asked the Admin AI to start the
game finished in the run before. The open session was the new, empty DefaultProject one; admin_ai found the game with
file_system scope 'projects' but could not run it (command_executor: 'private' or 'shared' only; 'projects_base/...' paths
are no real paths). After 54 tool calls the watchdog told it to request 'admin_standby' - it did, without a word to the
user, and again after the user's "?".
"""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.agents.constants import ADMIN_STATE_CONVERSATION, ADMIN_STATE_STANDBY, AGENT_TYPE_ADMIN
from src.agents import user_answer
from src.agents.user_answer import (after_silent_turn, pending_user_message, silent_turn_user_notice, user_message,
                                    USER_MESSAGE_KEY)

ASK = "Hello again :)\nCould you please start the game we just built and give me the URL so I can test it?\nThanks!"
FAILED = {"role": "tool", "tool_call_id": "c2", "name": "command_executor", "content": (
    "[Tool Execution Failed] Invalid 'scope'. Must be 'private' or 'shared'.")}
LISTED = {"role": "tool", "tool_call_id": "c1", "name": "file_system", "content": "Contents of '.' in main projects directory"}
CALL = {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]}


def run(coro):
    return asyncio.run(coro)


# ============================================================================================ is the user's message answered?
def test_a_typed_message_is_marked():
    message = user_message(ASK)
    assert message["role"] == "user" and message["content"] == ASK and message[USER_MESSAGE_KEY] is True
    # Round 6d: its id is no 'message_id' - the user's message is no message between agents (test_round6d)
    assert message["user_message_id"].startswith("user_") and "message_id" not in message


def test_only_tool_calls_after_it_leave_it_pending():
    ask = user_message(ASK)
    history = [{"role": "system", "content": "sys"}, ask, CALL, LISTED, CALL, FAILED,
               {"role": "system", "content": "[Framework Record]: request_state received"}]
    assert pending_user_message(history) is ask


def test_a_text_reply_or_a_delivery_to_the_user_answers_it():
    ask = user_message(ASK)
    assert pending_user_message([ask, CALL, LISTED, {"role": "assistant", "content": "The game runs at http://x:8080"}]) is None
    delivered = {"role": "tool", "name": "send_message", "content": "[Delivered to the user] The game runs."}
    assert pending_user_message([ask, CALL, delivered]) is None
    assert pending_user_message([ask, {"role": "assistant", "content": "<think>start it</think>  "}]) is ask  # thoughts only


def test_framework_messages_in_the_user_role_are_not_the_users():
    history = [{"role": "user", "content": "[System: Backend initialized, begin proactive startup sequence.]"}, CALL, LISTED,
               {"role": "user", "content": "[MESSAGE_ID: m1] [From @PM1 (PM)]: done"}]
    assert pending_user_message(history) is None
    assert pending_user_message([{"role": "user", "content": ASK}]) is None  # not typed by the user (no mark)


def _admin(history):
    return SimpleNamespace(agent_id="admin_ai", agent_type=AGENT_TYPE_ADMIN, state=ADMIN_STATE_STANDBY, status="processing",
                           message_history=history, set_status=lambda s, **k: None)


def test_two_messages_in_the_same_millisecond_have_their_own_ids():
    from unittest import mock
    with mock.patch.object(user_answer.time, "time", return_value=1796293035.399):   # 2026-12-03 18:17:15,399
        first, second = user_message("one"), user_message("two")
    assert first["user_message_id"] != second["user_message_id"]
    assert first["user_message_id"].startswith("user_1796293035399_")


def test_a_silent_turn_gets_one_more_turn_then_the_user_is_told_once():
    ask = user_message(ASK)
    agent = _admin([ask, CALL, LISTED, CALL, FAILED])
    manager = SimpleNamespace(send_to_ui=AsyncMock())
    assert run(after_silent_turn(manager, agent)) == "nudged"
    note = agent.message_history[-1]["content"]
    assert note.startswith("[Framework Note]: Your turn ended without an answer to the user's message: \"Hello again :) Could")
    assert "Write your answer to the user now as text" in note and "You may use more tools after that." in note
    manager.send_to_ui.assert_not_awaited()

    assert run(after_silent_turn(manager, agent)) == "told_user"
    sent = manager.send_to_ui.await_args.args[0]
    assert sent["type"] == "framework_notice" and sent["agent_id"] == "system"
    assert sent["content"].startswith("⚠️ The Admin AI ended its turn without answering your message \"Hello again :)")
    assert "(2 tool call(s)). The last one that failed - command_executor: [Tool Execution Failed] Invalid 'scope'" \
        in sent["content"]
    assert agent.message_history[-1]["content"].startswith("[Framework Record]: The user was told")

    assert run(after_silent_turn(manager, agent)) is None  # never more for the same message
    assert manager.send_to_ui.await_count == 1
    agent.message_history.append(user_message("?"))
    assert run(after_silent_turn(manager, agent)) == "nudged"  # a new message: the same again


def test_an_answered_message_needs_nothing():
    agent = _admin([user_message(ASK), CALL, LISTED, {"role": "assistant", "content": "Here is the URL."}])
    manager = SimpleNamespace(send_to_ui=AsyncMock())
    assert run(after_silent_turn(manager, agent)) is None and len(agent.message_history) == 4


def test_the_notice_without_a_failed_call():
    ask = user_message("x" * 200)
    text = silent_turn_user_notice([ask, CALL, LISTED], ask)
    assert "(1 tool call(s))." in text and "that failed" not in text and '"' + "x" * 77 + '..."' in text


# ============================================================================================ the scheduler at the end of a turn
def _sched(state, history):
    from src.agents.cycle_components.next_step_scheduler import NextStepScheduler
    manager = MagicMock()
    manager.schedule_cycle = AsyncMock(return_value=MagicMock())
    manager.send_to_ui = AsyncMock()
    manager.current_session_db_id = None
    agent = _admin(history)
    agent.state = state
    return NextStepScheduler(manager), manager, agent


def _ctx(agent):
    return SimpleNamespace(
        agent=agent, all_tool_results=[], tool_results_in_history=True, trigger_failover=False,
        needs_reactivation_after_cycle=False, is_retryable_error_type=False, retry_count=0, max_retries_for_cycle=3,
        cycle_completed_successfully=True, executed_tool_successfully_this_cycle=False, action_taken_this_cycle=True,
        state_change_requested_this_cycle=True, current_model_key_for_tracking="m", last_error_content="",
        last_error_obj=None, plan_submitted_this_cycle=False, thought_produced_this_cycle=False)


def test_the_admin_ai_going_to_standby_silently_gets_another_turn():
    for state in (ADMIN_STATE_STANDBY, ADMIN_STATE_CONVERSATION):
        sched, manager, agent = _sched(state, [user_message(ASK), CALL, FAILED])   # 2026-12-02 10:22:56
        run(sched.schedule_next_step(_ctx(agent)))
        manager.schedule_cycle.assert_awaited_once()
        run(sched.schedule_next_step(_ctx(agent)))                                  # silent again: the user is told
        manager.schedule_cycle.assert_awaited_once()
        assert manager.send_to_ui.await_args.args[0]["type"] == "framework_notice"


def test_a_turn_that_answered_ends():
    sched, manager, agent = _sched(ADMIN_STATE_STANDBY, [user_message(ASK), {"role": "assistant", "content": "Done: http://x"}])
    run(sched.schedule_next_step(_ctx(agent)))
    manager.schedule_cycle.assert_not_awaited()


# ============================================================================================ the watchdog
def test_the_watchdog_lets_an_admin_ai_that_answers_the_user_carry_on():
    from src.agents.cycle_handler import admin_user_waiting_note
    agent = _admin([user_message(ASK), CALL, LISTED, CALL, FAILED])
    note = admin_user_waiting_note(agent)
    assert note.startswith("[Framework Watchdog Intervention]: The user is still waiting for your answer to: \"Hello again")
    assert "(2 tool call(s) so far). Carry on if you need more tool calls" in note and "admin_standby" not in note
    agent.message_history.append({"role": "assistant", "content": "It runs."})
    assert admin_user_waiting_note(agent) is None
    worker = SimpleNamespace(agent_type="worker", state="worker_work", message_history=[user_message(ASK)])
    assert admin_user_waiting_note(worker) is None


# ============================================================================================ open a saved session
def _projects(tmp_path, monkeypatch, with_session_file=True):
    from src.config.settings import settings
    base = tmp_path / "projects"
    old = base / "Laptop_Snake_Multiplayer" / "startup_1796172721"
    (old / "shared_workspace" / "src" / "server").mkdir(parents=True)
    (old / "shared_workspace" / "src" / "server" / "server.py").write_text("print('serve')\n", encoding="utf-8")
    (old / "shared_workspace" / "PROJECT_PLAN.md").write_text("# Plan\n", encoding="utf-8")
    if with_session_file:
        (old / "agent_session_data.json").write_text("{}", encoding="utf-8")
    (base / "DefaultProject" / "startup_1796177655" / "shared_workspace").mkdir(parents=True)
    monkeypatch.setattr(settings, "PROJECTS_BASE_DIR", base)
    return base


def _manager(agents=None):
    admin = SimpleNamespace(agent_id="admin_ai", agent_type="admin", status="processing")
    all_agents = {"admin_ai": admin}
    all_agents.update(agents or {})
    manager = SimpleNamespace(
        agents=all_agents, bootstrap_agents=["admin_ai", "constitutional_guardian_ai"],
        current_project="DefaultProject", current_session="startup_1796177655", send_to_ui=AsyncMock(),
        pending_approval_pms=lambda project_name=None: [],
        session_manager=SimpleNamespace(save_session=AsyncMock(return_value=(True, "saved"))))

    async def load_session(project, session, preserve_agent_ids=None, keep_chat=False):
        manager.loaded = (project, session, preserve_agent_ids, keep_chat)
        manager.current_project, manager.current_session = project, session
        manager.agents["PM1"] = SimpleNamespace(agent_id="PM1", agent_type="pm", status="idle")
        return True, "loaded"

    async def set_project_session_context(project, session, loading=False):
        manager.context = (project, session, loading)
        manager.current_project, manager.current_session = project, session
    manager.load_session = load_session
    manager.set_project_session_context = set_project_session_context
    return manager


def test_project_and_session_are_read_from_a_path():
    from src.agents.session_open import split_project_session
    assert split_project_session("projects_base/Laptop_Snake_Multiplayer/startup_1796172721/shared_workspace/src", None) == \
        ("Laptop_Snake_Multiplayer", "startup_1796172721")
    assert split_project_session("Laptop_Snake_Multiplayer", "startup_1") == ("Laptop_Snake_Multiplayer", "startup_1")
    assert split_project_session("Laptop_Snake_Multiplayer/startup_2", "startup_1") == ("Laptop_Snake_Multiplayer", "startup_1")


def test_the_saved_sessions_are_listed(tmp_path, monkeypatch):
    from src.agents.session_open import find_project_dir, list_sessions_text
    base = _projects(tmp_path, monkeypatch)
    assert find_project_dir(base, "laptop snake multiplayer").name == "Laptop_Snake_Multiplayer"
    assert find_project_dir(base, "Nope") is None
    text = list_sessions_text(_manager(), base)
    assert "- project 'Laptop_Snake_Multiplayer', session 'startup_1796172721': 1 work file(s)" in text
    assert "project 'DefaultProject', session 'startup_1796177655': 0 work file(s)" in text and "no saved agents <- open now" in text
    assert text.endswith("Open one with system_help action 'open_session' (project, session); its workspace then is your 'shared' scope.")


def test_the_admin_ai_opens_the_finished_project(tmp_path, monkeypatch):
    from src.agents.session_open import open_session
    _projects(tmp_path, monkeypatch)
    manager = _manager()
    result = run(open_session(manager, "Laptop Snake Multiplayer", None, opener_id="admin_ai"))
    assert result["status"] == "success"
    assert manager.loaded == ("Laptop_Snake_Multiplayer", "startup_1796172721", ["admin_ai"], True)
    assert result["message"].startswith("Opened project 'Laptop_Snake_Multiplayer', session 'startup_1796172721'. Its workspace "
                                        "is now your 'shared' scope")
    assert "Its agents are back and idle: PM1 (pm)." in result["message"]
    assert result["message"].endswith("Its work files (1): src/server/server.py.")  # PROJECT_PLAN.md is no work file
    manager.session_manager.save_session.assert_not_awaited()  # the open session had no agents
    again = run(open_session(manager, "Laptop_Snake_Multiplayer", "startup_1796172721", opener_id="admin_ai"))
    assert again["status"] == "success" and "is already open" in again["message"]


def test_the_open_session_is_saved_first_when_it_has_agents(tmp_path, monkeypatch):
    from src.agents.session_open import open_session
    _projects(tmp_path, monkeypatch)
    manager = _manager({"W1": SimpleNamespace(agent_id="W1", agent_type="worker", status="idle")})
    assert run(open_session(manager, "Laptop_Snake_Multiplayer", None, opener_id="admin_ai"))["status"] == "success"
    manager.session_manager.save_session.assert_awaited_once_with("DefaultProject", "startup_1796177655")


def test_not_while_agents_work_or_a_plan_waits(tmp_path, monkeypatch):
    from src.agents.session_open import open_session
    _projects(tmp_path, monkeypatch)
    busy = _manager({"W1": SimpleNamespace(agent_id="W1", agent_type="worker", status="executing_tool")})
    result = run(open_session(busy, "Laptop_Snake_Multiplayer", None, opener_id="admin_ai"))
    assert result["status"] == "error" and "agents of the open project 'DefaultProject' are working (W1)" in result["message"]
    assert not hasattr(busy, "loaded")
    waiting = _manager()
    waiting.pending_approval_pms = lambda project_name=None: [SimpleNamespace(agent_id="PM2")]
    result = run(open_session(waiting, "Laptop_Snake_Multiplayer", None, opener_id="admin_ai"))
    assert result["status"] == "error" and "a project plan waits for the user's approval (PM2)" in result["message"]


def test_unknown_names_list_what_there_is(tmp_path, monkeypatch):
    from src.agents.session_open import open_session
    _projects(tmp_path, monkeypatch)
    result = run(open_session(_manager(), "Snake", None))
    assert result["status"] == "error" and result["message"].startswith("There is no project 'Snake'. Saved project sessions")
    result = run(open_session(_manager(), "Laptop_Snake_Multiplayer", "startup_1"))
    assert result["message"] == ("Project 'Laptop_Snake_Multiplayer' has no session 'startup_1'. Its sessions: "
                                 "'startup_1796172721'.")


def test_a_session_without_saved_agents_is_opened_without_agents(tmp_path, monkeypatch):
    from src.agents import agent_lifecycle
    from src.agents.session_open import open_session
    _projects(tmp_path, monkeypatch, with_session_file=False)
    manager = _manager({"W1": SimpleNamespace(agent_id="W1", agent_type="worker", status="idle")})
    manager.state_manager = SimpleNamespace(clear_state=MagicMock())

    async def delete(mgr, agent_id):
        mgr.agents.pop(agent_id)
        return True, "deleted"
    monkeypatch.setattr(agent_lifecycle, "delete_agent_instance", delete)
    result = run(open_session(manager, "Laptop_Snake_Multiplayer", None, opener_id="admin_ai"))
    assert result["status"] == "success" and "W1" not in manager.agents and "Its agents" not in result["message"]
    assert manager.context == ("Laptop_Snake_Multiplayer", "startup_1796172721", True)
    manager.state_manager.clear_state.assert_called_once()
    event = manager.send_to_ui.await_args.args[0]
    assert event["event"] == "session_loaded" and event["keep_chat"] is True


def test_loading_keeps_the_history_of_the_agent_that_opened_it(tmp_path, monkeypatch):
    from src.agents.session_manager import SessionManager
    _projects(tmp_path, monkeypatch)
    session_file = tmp_path / "projects" / "Laptop_Snake_Multiplayer" / "startup_1796172721" / "agent_session_data.json"
    old_history = [{"role": "system", "content": "old"}, {"role": "assistant", "content": "old answer"}]
    session_file.write_text(json.dumps({"teams": {}, "agent_to_team": {}, "dynamic_agents_config": {},
                                        "agent_histories": {"admin_ai": old_history}, "agent_states": {"admin_ai": "admin_standby"}}))

    def make_admin():
        admin = SimpleNamespace(agent_id="admin_ai", message_history=[{"role": "system", "content": "now"}, user_message(ASK)],
                                state="admin_conversation", status="processing")
        admin.set_state = lambda s: setattr(admin, "state", s)
        admin.set_status = lambda s: setattr(admin, "status", s)
        admin.clear_history = lambda: setattr(admin, "message_history", [])
        return admin

    def make_manager(admin):
        return SimpleNamespace(agents={"admin_ai": admin}, bootstrap_agents=["admin_ai"], push_agent_status_update=AsyncMock(),
                               send_to_ui=AsyncMock())
    state = SimpleNamespace(clear_state=MagicMock(), load_state=MagicMock(), get_agent_team=lambda a: None)

    admin = make_admin()
    manager = make_manager(admin)
    ok, _ = run(SessionManager(manager, state).load_session("Laptop_Snake_Multiplayer", "startup_1796172721",
                                                                 preserve_agent_ids=["admin_ai"], keep_chat=True))
    assert ok and admin.message_history[-1]["content"] == ASK and admin.state == "admin_conversation" and admin.status == "processing"
    assert manager.send_to_ui.await_args.args[0]["keep_chat"] is True

    admin = make_admin()                                                       # the UI's Load Session: as before
    manager = make_manager(admin)
    ok, _ = run(SessionManager(manager, state).load_session("Laptop_Snake_Multiplayer", "startup_1796172721"))
    assert ok and admin.message_history == old_history and admin.state == "admin_standby" and admin.status == "idle"
    assert "keep_chat" not in manager.send_to_ui.await_args.args[0]


# ============================================================================================ the tools
def test_system_help_lists_and_opens_sessions(tmp_path, monkeypatch):
    from src.tools.system_help import SystemHelpTool
    _projects(tmp_path, monkeypatch)
    manager = _manager()
    listed = run(SystemHelpTool().execute(agent_id="admin_ai", manager=manager, action="list_sessions"))
    assert listed["status"] == "success" and "Laptop_Snake_Multiplayer" in listed["message"]
    opened = run(SystemHelpTool().execute(agent_id="admin_ai", manager=manager, action="open_session",
                                          project="Laptop_Snake_Multiplayer"))
    assert opened["status"] == "success" and manager.loaded[2] == ["admin_ai"]
    bad = run(SystemHelpTool().execute(agent_id="admin_ai", manager=manager, action="open"))
    assert bad["message"] == ("Invalid action. Must be one of: get_time, search_logs, list_sessions, open_session, "
                              "ask_user_about_stuck_task.")  # Round 6h: + ask_user_about_stuck_task
    assert "open_session" in SystemHelpTool().get_detailed_usage(sub_action="open_session")


def _command(tmp_path, agent_id, **args):
    from src.tools.command_executor import CommandExecutionTool
    return run(CommandExecutionTool().execute(agent_id=agent_id, agent_sandbox_path=tmp_path, project_name="DefaultProject",
                                             session_name="startup_1796177655", action="run_command", **args))


@pytest.mark.parametrize("command", [
    "python projects_base/Laptop_Snake_Multiplayer/startup_1796172721/shared_workspace/src/server/server.py &",  # 10:21:29
    "python /projects_base/Laptop_Snake_Multiplayer/startup_1796172721/shared_workspace/src/server/server.py &",
    "cd /projects_base/Laptop_Snake_Multiplayer/startup_1796172721/shared_workspace && python src/server/server.py &",
    "python /home/tom/projects_base/Laptop_Snake_Multiplayer/startup_1796172721/shared_workspace/src/server/server.py &",
])
def test_a_projects_base_path_is_not_run(tmp_path, command):
    result = _command(tmp_path, "admin_ai", command=command, scope="private")
    assert result["status"] == "error" and result["message"].startswith(
        "Not run: 'projects_base/...' is how tool results shorten the folder that holds all projects")
    assert "system_help action 'open_session'" in result["message"]
    worker = _command(tmp_path, "W1", command=command, scope="private")
    assert worker["message"].endswith("Your project's files are in your working folder (scope 'shared'): write paths relative to it.")


def test_a_real_projects_base_folder_and_other_names_still_run(tmp_path):
    from src.tools.command_executor import projects_base_refusal
    assert projects_base_refusal("ls my_projects_base/x", tmp_path, True) is None
    assert projects_base_refusal("echo projects_base_x", tmp_path, True) is None
    (tmp_path / "projects_base").mkdir()
    assert projects_base_refusal("ls projects_base/", tmp_path, True) is None


def test_scope_projects_tells_the_admin_ai_how_to_run_a_saved_project(tmp_path):
    result = _command(tmp_path, "admin_ai", command="python src/server/server.py", scope="projects")   # 10:20:47
    assert result["message"].startswith("Invalid 'scope'. Must be 'private' or 'shared'. Commands do not run in the projects folder.")
    assert "open its session with system_help action 'open_session'" in result["message"]
    assert _command(tmp_path, "W1", command="ls", scope="projects")["message"] == "Invalid 'scope'. Must be 'private' or 'shared'."


def test_under_scope_projects_shared_workspace_is_a_real_folder(tmp_path, monkeypatch):
    from src.tools.file_system import FileSystemTool
    _projects(tmp_path, monkeypatch)
    listed = run(FileSystemTool().execute("admin_ai", tmp_path, scope="projects", action="list",
                                          path="Laptop_Snake_Multiplayer/startup_1796172721/shared_workspace"))
    assert listed["status"] == "success" and "taken as" not in str(listed.get("message"))
    assert any(item.get("name") == "PROJECT_PLAN.md" for item in listed.get("items", []))
    top = run(FileSystemTool().execute("admin_ai", tmp_path, scope="projects", action="list", path="shared_workspace"))
    assert "taken as" not in str(top.get("message"))   # 2026-12-02 10:19: it was listed as '.' (the projects folder)


def test_the_admin_prompts_name_the_open_project_and_how_to_open_another():
    from src.config.settings import settings
    assert "- Current Project: `{project_name}` (its workspace is the 'shared' scope)" in \
        settings.PROMPTS["admin_standard_framework_instructions"]
    for key in ("admin_ai_conversation_prompt", "admin_ai_standby_prompt"):   # the states that offer system_help
        assert "open its session first with `system_help` action 'open_session'" in settings.PROMPTS[key]


def test_the_stuck_task_notice_goes_to_the_main_chat():
    import inspect
    from src.agents import task_escalation
    assert '"type": "framework_notice"' in inspect.getsource(task_escalation.escalate)
    assert user_answer.FRAMEWORK_NOTICE_TYPE == "framework_notice"

# END OF FILE tests/unit/test_round6b.py
