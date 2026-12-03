# START OF FILE tests/unit/test_round6h.py
"""
Round 6h (2026-12-03 ~21:45, the run of Round 6g's analysis going on; the user: "the warning ended up showing up but the
system did not pause and it is still not like the usual card with all the options but rather only this text"):

W2's stuck task reached the ladder's SECOND rung - the Admin AI - with "Decide what happens to this task: tell PM1 what to
change ..., or ask the user". The Admin AI asked in its chat reply ("How would you like me to handle this stuck task? ...
Please let me know your decision"): plain text, no card, nothing paused. Round 6f's card comes only at the third rung (6
strikes, 10 minutes after the Admin AI was told). Now the Admin AI hands the task to the user with system_help
'ask_user_about_stuck_task': the same card at once, the system pauses, and the ladder counts it as the user's rung.
"""
import asyncio
import time

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.agents import task_escalation
from src.agents.constants import BOOTSTRAP_AGENT_ID
from tests.unit.test_round6f import LAST_ERROR, _card, _manager

TASK = "967dd2b0-4b92-4eb2-a0a0-4c123ef90149"
OTHER = "bf2b8827-0c55-4a0e-9a3c-1d2e3f4a5b6c"


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def _clean():
    task_escalation.clear_admin_escalations()
    yield
    task_escalation.clear_admin_escalations()


def _told_admin(manager, worker="W1", task=TASK, count=4):
    return run(task_escalation.escalate(manager, manager.agents[worker], task, count, "admin", LAST_ERROR))


def _ask(manager, **kwargs):
    from src.tools.system_help import SystemHelpTool
    return run(SystemHelpTool().execute(BOOTSTRAP_AGENT_ID, manager, action="ask_user_about_stuck_task", **kwargs))


# ============================================================================================ what the Admin AI is told
def test_the_admin_ai_is_told_how_to_ask_the_user():
    manager = _manager()
    assert _told_admin(manager) == BOOTSTRAP_AGENT_ID
    text = manager.interaction_handler.route_and_activate_agent_message.await_args.kwargs["message_content"]
    assert f"call system_help with action 'ask_user_about_stuck_task' and task_id '{TASK}'" in text
    assert "the user gets a decision card and ALL agents pause until they answer" in text
    assert "Do NOT ask the user in a text reply - that shows no card and pauses nothing." in text
    assert "or ask the user." not in text                                           # the old free-text option
    from src.tools.system_help import SystemHelpTool
    tool = SystemHelpTool()
    assert "'ask_user_about_stuck_task'" in tool.description and "**Action: ask_user_about_stuck_task**" in \
        tool.get_detailed_usage(sub_action="ask_user_about_stuck_task")


# ============================================================================================ the card, at once
def test_the_admin_ai_hands_the_task_to_the_user_as_a_card():
    manager = _manager()
    _told_admin(manager)
    result = _ask(manager, task_id=TASK[:8], reason="Should W1 fix the test or should the task be dropped?")
    assert result["status"] == "success"
    assert "the user now sees a decision card" in result["message"].lower() and "end your turn now" in result["message"]
    cards = _card(manager)
    assert len(cards) == 1 and cards[0]["agent_id"] == "W1" and cards[0]["task_id"] == TASK
    assert cards[0]["content"].startswith("[Needs your decision] W1 is STUCK") and "All agents are PAUSED" in cards[0]["content"]
    assert cards[0]["content"].endswith("The Admin AI asks you: Should W1 fix the test or should the task be dropped?")
    escalation = manager.cg_escalation
    assert escalation.is_system_paused() and "stuck task" in escalation.cycle_block_reason(manager.agents["W3"])
    assert _ask(manager, task_id=TASK)["status"] == "error"                       # handed over once


def test_the_ladder_does_not_ask_the_user_twice():
    manager = _manager()
    worker = manager.agents["W1"]
    worker._forced_reports_by_task = {TASK: 4}
    worker._escalation_ladder_by_task = {TASK: {"level": 2, "at": time.monotonic() - 900, "count": 4}}
    _told_admin(manager)
    _ask(manager)                                                                   # the only one: no id needed
    state = worker._escalation_ladder_by_task[TASK]
    assert state["level"] == len(task_escalation.ESCALATION_LADDER) and state["count"] == 4
    state["at"] -= 3600                                                             # long after
    assert task_escalation.next_rung(worker, TASK, 6) is None                       # Round 6f's rung: not a second card
    assert task_escalation.next_rung(worker, TASK, 4 + task_escalation.USER_REMINDER_EVERY) == "user"


def test_which_task_is_meant():
    manager = _manager()
    assert _ask(manager)["message"].startswith("No stuck task was named to hand to the user. Stuck tasks you were told "
                                               "about: none.")
    _told_admin(manager)
    _told_admin(manager, worker="W3", task=OTHER)
    two = _ask(manager)                                                             # two wait: the id is needed
    assert two["status"] == "error" and f"'{TASK}' (W1)" in two["message"] and f"'{OTHER}' (W3)" in two["message"]
    assert _ask(manager, task_id="967d")["status"] == "error"                       # under 8 characters
    assert _ask(manager, task_id="nope-1234")["status"] == "error"
    assert _ask(manager, task_id=OTHER)["status"] == "success" and _card(manager)[0]["agent_id"] == "W3"
    assert "The Admin AI asks you" not in _card(manager)[0]["content"]           # no reason given: nothing added


def test_the_ladders_own_user_rung_closes_it_for_the_admin_ai():
    manager = _manager()
    _told_admin(manager)
    run(task_escalation.escalate(manager, manager.agents["W1"], TASK, 6, "user", LAST_ERROR))
    assert len(_card(manager)) == 1
    assert _ask(manager, task_id=TASK)["status"] == "error" and len(_card(manager)) == 1


def test_without_a_pausing_ui_nothing_is_promised():
    manager = _manager()
    _told_admin(manager)
    manager.cg_escalation = None
    result = _ask(manager, task_id=TASK)
    assert result["status"] == "error" and "cannot be shown now" in result["message"]

# END OF FILE tests/unit/test_round6h.py
