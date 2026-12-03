# START OF FILE tests/unit/test_round5x.py
"""
Round 5x: a stuck task climbs a ladder - its PM, then the Admin AI, then the user.

2026-12-01 17:08-18:55 (WiFi_Multiplayer_Snake_Game, qwen3.5:4b) W2 could not finish "Write pytest tests for client game
mechanics in tests/test_client/test_client.py" (the client is JavaScript): its "finished" was refused 10 times, it was
forced to report 6 times, PM1 was told twice and went back to advising, and nobody else heard of it until the user
stopped the run. A task is now STUCK once more each time its worker is forced to report on it and each time its
"finished" is refused for a problem it was already refused for; at 2 the PM is told, at 4 the Admin AI, at 6 the user
(a notice in the UI - nothing is paused), and the user again every 6 more.
"""
import asyncio
import logging
import types
from contextlib import contextmanager

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order


@pytest.fixture(autouse=True)
def no_gap(monkeypatch):
    """These tests count strikes; Round 5y's time between rungs is tested in test_round5y.py."""
    import src.agents.task_escalation as escalation
    monkeypatch.setattr(escalation, "ESCALATION_MIN_GAP_SECONDS", 0.0)

REFUSED_MISSING = ("Task 'ef2cb938' was NOT marked finished: its files still have these defects:\n- "
                   "tests/test_client/test_client.py does NOT exist: the task says to make it.")
REFUSED_IMPORTS = ("Task 'ef2cb938' was NOT marked finished: its files still have these defects:\n- "
                   "tests/test_client/test_client.py imports NO project module (only the standard library / test "
                   "libraries)")
TASK = "Write pytest tests for client game mechanics in tests/test_client/test_client.py"


def run(coro):
    return asyncio.run(coro)


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


def _team(with_admin: bool = True):
    sent, ui = [], []

    class Handler:
        async def route_and_activate_agent_message(self, sender_id, target_identifier, message_content):
            sent.append((sender_id, target_identifier, message_content))
            return {"status": "queued"}, None

    async def send_to_ui(payload):
        ui.append(payload)
    pm = types.SimpleNamespace(agent_id="PM1", agent_type="pm")
    worker = types.SimpleNamespace(agent_id="W2", agent_type="worker", active_task_id="ef2cb938",
                                   _injected_task_description=TASK, message_history=[])
    agents = {"PM1": pm, "W2": worker}
    if with_admin:
        agents["admin_ai"] = types.SimpleNamespace(agent_id="admin_ai", agent_type="admin")
    manager = types.SimpleNamespace(interaction_handler=Handler(), send_to_ui=send_to_ui, agents=agents,
                                    state_manager=types.SimpleNamespace(get_agent_team=lambda agent_id: "team_x",
                                                                        get_agents_in_team=lambda team: [pm, worker]))
    return manager, worker, sent, ui


# ============================================================================================ the ladder
def test_the_ladder():
    from src.agents.task_escalation import ESCALATION_LADDER, next_rung
    assert ESCALATION_LADDER == ((2, "pm"), (4, "admin"), (6, "user"))
    agent = object.__new__(type("A", (), {}))
    assert [next_rung(agent, "t", n) for n in range(1, 19)] == [None, "pm", None, "admin", None, "user", None, None, None,
                                                                None, None, "user", None, None, None, None, None, "user"]


def test_a_refusal_for_a_known_problem_is_a_strike():
    from src.agents.task_escalation import forced_report_count, record_refusal
    agent = types.SimpleNamespace(agent_id="W2")
    # 2026-12-01: the two refusals alternated - each new problem is progress, each one seen before is a strike
    assert record_refusal(agent, "ef2cb938", REFUSED_MISSING) is None
    assert record_refusal(agent, "ef2cb938", REFUSED_IMPORTS) is None
    assert forced_report_count(agent, "ef2cb938") == 0
    assert record_refusal(agent, "ef2cb938", REFUSED_MISSING) is None
    assert record_refusal(agent, "ef2cb938", "  " + REFUSED_IMPORTS.replace(" ", "  ")) == ("ef2cb938", 2, "pm")
    assert record_refusal(agent, "other", REFUSED_MISSING) is None                       # another task: its own count
    assert record_refusal(agent, "", REFUSED_MISSING) is None


def test_forced_reports_and_refusals_add_up_on_one_task():
    from src.agents.task_escalation import record_forced_report, record_refusal
    agent = types.SimpleNamespace(agent_id="W2", active_task_id="ef2cb938")
    assert record_forced_report(agent) is None
    record_refusal(agent, "ef2cb938", REFUSED_MISSING)
    assert record_refusal(agent, "ef2cb938", REFUSED_MISSING) == ("ef2cb938", 2, "pm")
    assert record_forced_report(agent) is None
    assert record_forced_report(agent) == ("ef2cb938", 4, "admin")


# ============================================================================================ who is told
def test_the_pm_the_admin_ai_and_the_user_are_told():
    from src.agents.task_escalation import escalate
    manager, worker, sent, ui = _team()
    with quiet():
        assert run(escalate(manager, worker, "ef2cb938", 2, "pm", REFUSED_IMPORTS)) == "PM1"
        assert run(escalate(manager, worker, "ef2cb938", 4, "admin", REFUSED_IMPORTS)) == "admin_ai"
        assert run(escalate(manager, worker, "ef2cb938", 6, "user", REFUSED_IMPORTS)) == "user"
    assert [(sender, target) for sender, target, _ in sent] == [("constitutional_guardian_ai", "PM1"),
                                                                 ("constitutional_guardian_ai", "admin_ai")]
    pm_text, admin_text = sent[0][2], sent[1][2]
    assert pm_text.startswith(f"[Framework Escalation] W2 has been STUCK 2 times on task ef2cb938 ('{TASK}') (forced to "
                              "stop and report, or its 'finished' refused for a problem it had been refused for before).")
    assert "If it stays stuck, the Admin AI and then the user are told." in pm_text
    assert admin_text.startswith(f"[Framework Escalation] W2 is STUCK on task ef2cb938 ('{TASK}'): 4 times")
    assert "Its PM PM1 was told and the task is still stuck." in admin_text
    assert "Decide what happens to this task: tell PM1 what to change" in admin_text
    # Round 6h: the user is asked with a decision card (system_help ask_user_about_stuck_task), not in a text reply
    assert "action 'ask_user_about_stuck_task' and task_id 'ef2cb938'" in admin_text
    assert "Do NOT ask the user in a text reply" in admin_text
    assert len(ui) == 1 and ui[0]["type"] == "framework_notice"  # Round 6b: shown in the main chat
    notice = ui[0]["content"]
    assert notice.startswith(f"[Needs your decision] W2 is STUCK on task ef2cb938 ('{TASK}'): 6 times")
    assert "PM1 and the Admin AI were told; it is still stuck." in notice and "The other agents keep working." in notice
    assert "imports NO project module" in notice


def test_without_a_pm_or_an_admin_ai_nobody_is_told():
    from src.agents.task_escalation import escalate
    manager, worker, sent, ui = _team(with_admin=False)
    manager.state_manager = types.SimpleNamespace(get_agent_team=lambda agent_id: None, get_agents_in_team=lambda t: [])
    with quiet():
        assert run(escalate(manager, worker, "t", 2, "pm")) is None
        assert run(escalate(manager, worker, "t", 4, "admin")) is None
    assert sent == [] and ui == []


def test_the_scheduler_climbs_the_ladder():
    from src.agents.cycle_components.next_step_scheduler import NextStepScheduler
    manager, worker, sent, ui = _team()
    worker.message_history = [{"role": "tool", "name": "code_editor",
                               "content": "[Tool Execution Failed] Code edit failed: 0 chunks succeeded"}]
    scheduler = NextStepScheduler(manager)
    with quiet():
        for _ in range(6):
            run(scheduler._note_forced_report(worker))
    assert [target for _, target, _ in sent] == ["PM1", "admin_ai"]
    assert len(ui) == 1 and "STUCK on task ef2cb938" in ui[0]["content"] and "0 chunks succeeded" in ui[0]["content"]


def test_a_workers_repeated_refusal_climbs_the_ladder():
    from src.tools.project_management import ProjectManagementTool
    manager, worker, sent, ui = _team()
    tool = object.__new__(ProjectManagementTool)
    task = {"uuid": "ef2cb938", "description": TASK}
    with quiet():
        for text in (REFUSED_MISSING, REFUSED_IMPORTS, REFUSED_MISSING, REFUSED_IMPORTS):
            run(tool._note_stuck_refusal({"status": "error", "message": text}, task, "W2", {"manager": manager}))
    assert [target for _, target, _ in sent] == ["PM1"]                                    # 2 strikes
    assert "STUCK 2 times on task ef2cb938" in sent[0][2] and "imports NO project module" in sent[0][2]
    # a PM's refusal, or no manager: not counted
    pm_tool_calls = [({"status": "error", "message": REFUSED_MISSING}, "PM1", {"manager": manager}),
                     ({"status": "error", "message": REFUSED_MISSING}, "W2", {})]
    with quiet():
        for refusal, caller, kwargs in pm_tool_calls * 3:
            run(tool._note_stuck_refusal(refusal, task, caller, kwargs))
    assert len(sent) == 1 and ui == []

# END OF FILE tests/unit/test_round5x.py
