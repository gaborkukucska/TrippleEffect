# START OF FILE tests/unit/test_round6a.py
"""
Round 6a: the Admin AI reads the result of a tool call that FAILED.

2026-12-02 09:51 (Laptop_Snake_Multiplayer, nemotron-3.5-lightning via OpenRouter): all six kick-off tasks were done by
09:12. The user asked "Can you please start it for me and give me the URL?"; admin_ai read the README and server.py, ran
`cd /shared_workspace && python src/server/server.py &` - which failed ("cd: can't cd to /shared_workspace") - and its
turn ended there: "finished conversation turn cleanly without pending tool results". The user got no answer.
"""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.agents.constants import ADMIN_STATE_CONVERSATION, ADMIN_STATE_STANDBY, AGENT_TYPE_ADMIN
from src.agents.cycle_components.next_step_scheduler import NextStepScheduler

FAILED_START = {"role": "tool", "tool_call_id": "c1", "name": "command_executor", "content": (
    "Command started in the background (shell exit code 0). ...\n[Framework check 2.5 s after the start:] the background "
    "process has already ENDED - it is NOT running. Its output (.te_background/bg_20261202_095106_279789.log):\n"
    "/bin/sh: 1: cd: can't cd to /shared_workspace\nFix that error and start it again.")}


def make(state):
    manager = MagicMock()
    manager.schedule_cycle = AsyncMock(return_value=MagicMock())
    manager.send_to_ui = AsyncMock()
    manager.current_session_db_id = None
    agent = SimpleNamespace(agent_id="admin_ai", agent_type=AGENT_TYPE_ADMIN, state=state, status="processing",
                            message_history=[{"role": "system", "content": "sys"}], set_status=lambda s, **k: None)
    return NextStepScheduler(manager), manager, agent


def ctx(agent, results, tool_ok):
    return SimpleNamespace(
        agent=agent, all_tool_results=results, tool_results_in_history=True, trigger_failover=False,
        needs_reactivation_after_cycle=False, is_retryable_error_type=False, retry_count=0, max_retries_for_cycle=3,
        cycle_completed_successfully=True, executed_tool_successfully_this_cycle=tool_ok, action_taken_this_cycle=True,
        state_change_requested_this_cycle=False, current_model_key_for_tracking="m", last_error_content="",
        last_error_obj=None, plan_submitted_this_cycle=False, thought_produced_this_cycle=False)


def test_a_failed_tool_call_gives_the_admin_ai_another_turn():
    for state in (ADMIN_STATE_STANDBY, ADMIN_STATE_CONVERSATION):
        sched, manager, agent = make(state)
        asyncio.run(sched.schedule_next_step(ctx(agent, [FAILED_START], tool_ok=False)))
        manager.schedule_cycle.assert_awaited_once()


def test_a_successful_tool_call_still_does():
    sched, manager, agent = make(ADMIN_STATE_STANDBY)
    asyncio.run(sched.schedule_next_step(ctx(agent, [dict(FAILED_START, content="1: # README")], tool_ok=True)))
    manager.schedule_cycle.assert_awaited_once()


def test_a_turn_without_tool_calls_ends():
    sched, manager, agent = make(ADMIN_STATE_CONVERSATION)
    asyncio.run(sched.schedule_next_step(ctx(agent, [], tool_ok=False)))
    manager.schedule_cycle.assert_not_awaited()




# ============================================================================================ an invented workspace root
def _fs(tmp_path, **args):
    from src.tools.file_system import FileSystemTool
    return asyncio.run(FileSystemTool().execute("W2", tmp_path, scope="private", **args))


def test_an_invented_workspace_root_is_the_project_folder(tmp_path):
    (tmp_path / "PROJECT_PLAN.md").write_text("# Plan\n", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    read = _fs(tmp_path, action="read", filename="/workspace/PROJECT_PLAN.md")       # 2026-12-02: 41 failed calls
    assert read["status"] == "success" and "# Plan" in read["content"]
    assert "'/workspace/PROJECT_PLAN.md' was taken as 'PROJECT_PLAN.md': paths are relative to the project folder" \
        in read["message"]
    assert _fs(tmp_path, action="list", path="/workspace")["status"] == "success"
    assert _fs(tmp_path, action="list", path="/shared_workspace/docs")["status"] == "success"
    assert "taken as" not in str(_fs(tmp_path, action="read", filename="PROJECT_PLAN.md").get("message"))


def test_a_real_workspace_folder_is_left_alone(tmp_path):
    (tmp_path / "workspace").mkdir()
    (tmp_path / "workspace" / "notes.md").write_text("real\n", encoding="utf-8")
    read = _fs(tmp_path, action="read", filename="workspace/notes.md")
    assert read["status"] == "success" and read["content"] == "1: real\n" and "taken as" not in str(read.get("message"))


def test_cd_to_an_invented_shared_workspace_is_dropped():
    from src.tools.command_executor import _CD_PREFIX_PATTERN
    assert _CD_PREFIX_PATTERN.sub("", "cd /shared_workspace && python src/server/server.py &").strip() == \
        "python src/server/server.py &"                                              # 2026-12-02 09:51:06
    assert _CD_PREFIX_PATTERN.sub("", "cd /home/x/shared_workspace && ls").strip() == "ls"
    assert _CD_PREFIX_PATTERN.sub("", "cd src && ls").strip() == "cd src && ls"

# END OF FILE tests/unit/test_round6a.py
