# START OF FILE tests/unit/test_round6j.py
"""
Round 6j (code review of 2026-12-21, dead code): what was removed had no caller. Two things found on the way:

1. stop_cg_heartbeat_timer had no caller because the call was missing: cleanup_providers stopped the PM timer, the
   Guardian's heartbeat went on during the shutdown and could start a cycle after the database was closed.
2. Tools are discovered from the files in src/tools: removing one there must never remove a tool.
"""
import asyncio
import types


def test_shutdown_stops_both_timers_before_the_database_closes(monkeypatch):
    from src.agents import manager as manager_module
    from src.agents.manager import AgentManager
    order = []

    async def nothing():
        return None

    async def close_db():
        order.append(("database closed", me._cg_heartbeat_task, me._pm_manage_task))

    async def go():
        me._pm_manage_task = pm = asyncio.create_task(asyncio.sleep(60))
        me._cg_heartbeat_task = heartbeat = asyncio.create_task(asyncio.sleep(60))
        await asyncio.sleep(0)
        await AgentManager.cleanup_providers(me)
        return pm, heartbeat

    me = types.SimpleNamespace(current_session_db_id=None, agents={},
                               performance_tracker=types.SimpleNamespace(save_metrics=nothing),
                               key_manager=types.SimpleNamespace(save_quarantine_state=nothing))
    me.stop_pm_manage_timer = types.MethodType(AgentManager.stop_pm_manage_timer, me)
    me.stop_cg_heartbeat_timer = types.MethodType(AgentManager.stop_cg_heartbeat_timer, me)
    monkeypatch.setattr(manager_module, "close_db_connection", close_db)
    pm, heartbeat = asyncio.run(go())
    assert pm.cancelled() and heartbeat.cancelled()
    assert order == [("database closed", None, None)]


def test_every_tool_is_still_discovered():
    from src.tools.executor import ToolExecutor
    assert sorted(ToolExecutor().tools) == TOOLS


TOOLS = [
    "asset_search", "code_editor", "codebase_search", "command_executor", "file_system", "github_tool",
    "knowledge_base", "manage_team", "mark_message_read", "project_management", "resolve_concern", "send_message",
    "system_help", "test_runner", "tool_information", "web_search", "zim_search",
]

# END OF FILE tests/unit/test_round6j.py
