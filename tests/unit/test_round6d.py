# START OF FILE tests/unit/test_round6d.py
"""
Round 6d (runs of 2026-12-02 11:47-12:08 on Round 6b and 12:44-12:58 on Round 6c, nemotron-3.5-lightning for the Admin AI):

* Round 6b gave the user's typed message a 'message_id', so message_delivery listed it under "[NEW MESSAGE(S) FOR YOU]" with
  "answer with send_message ... then acknowledge it with mark_message_read": 11:49:02 and 12:46:19 admin_ai answered the
  startup instruction with mark_message_read; 11:55:43 it marked the user's "There is nothing at ..." read (the message left
  its history);
* 12:46:19 its welcome ("Hey! TrippleEffect Admin AI here. How can I help you today? ...") came in the same reply as that
  call: text next to a tool call goes to the internal comms panel only - the user saw no greeting, and the framework
  counted the text as an answer;
* the turn ended there: in 'startup' (Round 6c no longer let the Guardian reset admin_ai to admin_standby) a turn with a tool
  call got no further turn, and the user's own first message would have ended the same way.
"""
import asyncio
import types
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.agents.constants import (ADMIN_STATE_CONVERSATION, ADMIN_STATE_STANDBY, ADMIN_STATE_STARTUP, AGENT_TYPE_ADMIN)
from src.agents.user_answer import (USER_MESSAGE_ID_KEY, USER_MESSAGE_KEY, WAITING_ATTR, after_silent_turn, is_user_message,
                                    pending_for, pending_user_message, user_message)

STARTUP = "[System: Backend initialized, begin proactive startup sequence. Introduce yourself briefly.]"
WELCOME = ("Hey! TrippleEffect Admin AI here. How can I help you today? Whether you want to start a new project, get updates, "
           "adjust settings, or just chat, I'm at your service. What's on your mind?")
ASK = "Hello again :) Please start the game we have just built and give me the URL so I can test it. Thanks!"
MARK_CALL = {"id": "call-14aa", "name": "mark_message_read", "arguments": {"message_id": "user_1796186706106"}}


def run(coro):
    return asyncio.run(coro)


def _admin(history, state=ADMIN_STATE_STARTUP, waiting=None):
    agent = SimpleNamespace(agent_id="admin_ai", agent_type=AGENT_TYPE_ADMIN, state=state, status="processing",
                            message_history=history, read_message_ids={}, set_status=lambda s, **k: None)
    setattr(agent, WAITING_ATTR, waiting)
    return agent


def _old_style(text):
    """A typed message as Rounds 6b / 6c saved it in a session file (its id was a 'message_id')."""
    message = user_message(text)
    message["message_id"] = message.pop(USER_MESSAGE_ID_KEY)
    return message


# ============================================================================================ no "NEW MESSAGE" for the user's message
def test_a_typed_message_is_no_message_between_agents():
    message = user_message(ASK)
    assert message[USER_MESSAGE_KEY] is True and message[USER_MESSAGE_ID_KEY].startswith("user_")
    assert "message_id" not in message and is_user_message(message) and is_user_message(_old_style(ASK))
    assert not is_user_message({"role": "user", "content": STARTUP}) and not is_user_message({"role": "tool", "from_user": 1})


def test_the_new_messages_block_leaves_the_users_message_out():
    from src.agents.message_delivery import new_messages_block, unread_messages
    from src.agents.tool_activity import unread_message_ids
    for typed in (user_message(ASK), _old_style(ASK)):          # new, and a history saved by Rounds 6b / 6c
        agent = _admin([{"role": "system", "content": "sys"}, typed])
        assert unread_messages(agent, agent.message_history) == []
        assert unread_message_ids(agent) == []
        assert new_messages_block(agent, agent.message_history) is None
    from_pm = {"role": "user", "content": "[MESSAGE_ID: msg_1] [From @PM1]: Project audit complete.", "message_id": "msg_1"}
    agent = _admin([user_message(ASK), from_pm])                  # a PM's message is still one
    assert unread_message_ids(agent) == ["msg_1"]
    block = new_messages_block(agent, agent.message_history)
    assert block.startswith("[NEW MESSAGE(S) FOR YOU") and "msg_1" in block and ASK not in block


# ============================================================================================ only what the user saw answers them
def test_text_next_to_a_tool_call_is_no_answer():
    typed = user_message(ASK)
    with_call = {"role": "assistant", "content": WELCOME, "tool_calls": [MARK_CALL]}            # 12:46:19
    result = {"role": "tool", "name": "mark_message_read", "tool_call_id": "call-14aa", "content": "marked"}
    assert pending_user_message([typed, with_call, result]) is typed
    assert pending_user_message([typed, with_call, result, {"role": "assistant", "content": WELCOME}]) is None
    delivered = {"role": "tool", "name": "send_message", "content": "[Delivered to the user]: your message is shown."}
    assert pending_user_message([typed, with_call, delivered]) is None                       # a send_message IS shown


# ============================================================================================ the startup instruction is not typed
def _manager(admin):
    from src.agents.manager import AgentManager
    manager = object.__new__(AgentManager)
    manager.agents = {"admin_ai": admin}
    manager.current_project, manager.current_session, manager.current_session_db_id = "DefaultProject", "s1", None
    manager.scheduled = []

    async def schedule_cycle(agent, retry_count=0):
        manager.scheduled.append(agent.agent_id)
    manager.schedule_cycle = schedule_cycle
    manager.send_to_ui = AsyncMock()
    manager.push_agent_status_update = AsyncMock()
    manager.set_project_session_context = AsyncMock()
    return manager


def test_the_startup_instruction_is_not_a_typed_message():
    from src.agents.manager import STARTUP_CLIENT_ID
    admin = SimpleNamespace(agent_id="admin_ai", agent_type="admin", status="idle", state=ADMIN_STATE_STARTUP,
                            message_history=[{"role": "system", "content": "p"}])
    manager = _manager(admin)
    run(manager.handle_user_message(STARTUP, client_id=STARTUP_CLIENT_ID))
    assert admin.message_history[-1] == {"role": "user", "content": STARTUP}
    assert getattr(admin, WAITING_ATTR, None) is None and manager.scheduled == ["admin_ai"]
    run(manager.handle_user_message(ASK, client_id="127.0.0.1"))
    typed = admin.message_history[-1]
    assert typed[USER_MESSAGE_KEY] is True and getattr(admin, WAITING_ATTR) is typed


# ============================================================================================ 'startup' gets the conversation's turns
def _context(agent, tool_results, state_change=False):
    return SimpleNamespace(
        agent=agent, all_tool_results=tool_results, tool_results_in_history=True, trigger_failover=False,
        needs_reactivation_after_cycle=False, is_retryable_error_type=False, retry_count=0, max_retries_for_cycle=3,
        cycle_completed_successfully=True, executed_tool_successfully_this_cycle=bool(tool_results),
        action_taken_this_cycle=True, state_change_requested_this_cycle=state_change, current_model_key_for_tracking="m",
        last_error_content="", last_error_obj=None, plan_submitted_this_cycle=False, thought_produced_this_cycle=False)


def _schedule(agent, tool_results):
    from src.agents.cycle_components.next_step_scheduler import NextStepScheduler
    manager = MagicMock()
    manager.schedule_cycle = AsyncMock(return_value=MagicMock())
    manager.send_to_ui = AsyncMock()
    manager.current_session_db_id = None
    run(NextStepScheduler(manager).schedule_next_step(_context(agent, tool_results)))
    return manager


def test_the_welcome_of_1246_with_a_tool_call_gets_another_turn():
    result = {"role": "tool", "name": "mark_message_read", "tool_call_id": "call-14aa",
              "content": "Message 'user_1796186706106' marked as read."}
    agent = _admin([{"role": "user", "content": STARTUP},
                    {"role": "assistant", "content": WELCOME, "tool_calls": [MARK_CALL]}, result])
    _schedule(agent, [result]).schedule_cycle.assert_awaited_once()


def test_a_first_request_in_startup_is_answered():
    typed = user_message(ASK)
    listed = {"role": "tool", "name": "system_help", "content": "Saved sessions: Laptop_Snake_Multiplayer/startup_1796172721"}
    agent = _admin([typed, {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]}, listed], waiting=typed)
    _schedule(agent, [listed]).schedule_cycle.assert_awaited_once()                     # the tool's result is read

    agent = _admin([typed, {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]}, listed], waiting=typed)
    manager = _schedule(agent, [])                                                      # a turn that ends silent
    manager.schedule_cycle.assert_awaited_once()
    assert agent.message_history[-1]["content"].startswith("[Framework Note]: Your turn ended without an answer")


def test_a_welcome_without_a_tool_call_ends_the_turn():
    agent = _admin([{"role": "user", "content": STARTUP}, {"role": "assistant", "content": WELCOME}])
    _schedule(agent, []).schedule_cycle.assert_not_awaited()
    assert run(after_silent_turn(SimpleNamespace(send_to_ui=AsyncMock()), agent)) is None


def test_the_watchdog_knows_the_user_waits_in_startup():
    from src.agents.cycle_handler import admin_user_waiting_note
    typed = user_message(ASK)
    for state in (ADMIN_STATE_STARTUP, ADMIN_STATE_CONVERSATION, ADMIN_STATE_STANDBY):
        agent = _admin([typed, {"role": "assistant", "content": "", "tool_calls": [{"id": "c1"}]}], state=state,
                       waiting=typed)
        assert admin_user_waiting_note(agent).startswith("[Framework Watchdog Intervention]: The user is still waiting")
    assert pending_for(_admin([typed, {"role": "assistant", "content": "Here it is."}], waiting=typed)) is None

# END OF FILE tests/unit/test_round6d.py
