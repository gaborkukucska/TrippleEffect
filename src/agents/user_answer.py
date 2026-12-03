# START OF FILE src/agents/user_answer.py
"""
Round 6b: the user's message is answered - the Admin AI may use as many tools as it needs, but its turn does not end in
silence.

2026-12-02 10:20-10:25 (nvidia/nemotron-3.5-lightning on OpenRouter): the user asked "Could you please start the game we just
built and give me the URL so I can test it?". admin_ai made 54 tool calls in 5 minutes, then the framework's watchdog told
it "If you are stuck or have completed your work here, call the 'request_state' tool with 'admin_standby'" - it did, without
a word to the user. The user typed "?" and admin_ai went to standby again, silent. Now:

* a message the USER typed is marked (USER_MESSAGE_KEY) when it is added to the Admin AI's history;
* pending_user_message(): the last such message when no text reply (and no send_message to the user) came after it;
  Round 6c: also after `mark_message_read` took the message out of the history (2026-12-02 11:55:43 the user wrote
  "There is nothing at http://0.0.0.0:9090/"; admin_ai marked it read, restarted the server and went to
  admin_conversation without a word - the message was gone, so nothing was pending). The Admin AI keeps the user's last
  message (WAITING_ATTR, set by the manager); its mark_message_read result is where it stood in the history;
* when the Admin AI's turn ends while the message is pending, the framework gives it ONE more turn with
  silent_turn_note(); if that turn ends silent too, the user gets ONE notice in the main chat (silent_turn_user_notice():
  their message, how many tool calls were made, the last failed one) - per user message, never more;
* the cycles watchdog does not send an Admin AI that is answering the user to standby: it reminds it that the user is
  waiting (user_waiting_note()) and lets it carry on.

Round 6d (runs of 2026-12-02 11:47 and 12:44): the user's message is NOT a message between agents. Round 6b gave it a
`message_id`, so message_delivery.new_messages_block() listed it under "[NEW MESSAGE(S) FOR YOU]" with "answer with
send_message ... then acknowledge it with mark_message_read". The Admin AI then acknowledged the user's messages instead of
answering them: 11:49:02 and 12:46:19 it answered the startup greeting with mark_message_read, 11:55:43 it marked the
user's "There is nothing at http://0.0.0.0:9090/" read (the message left its history). At 12:46:19 its welcome text came in
the same reply as that call - text written next to a tool call goes to the internal comms panel, never to the main chat -
and the user saw no greeting at all. Now:

* the id of a typed message is USER_MESSAGE_ID_KEY ('user_message_id'): the inter-agent message machinery (unread lists,
  mark_message_read, the read-message filter) keys on 'message_id' and no longer sees it; a history saved by Rounds 6b / 6c
  (its user messages carry 'message_id') is still read (message_delivery / tool_activity skip USER_MESSAGE_KEY entries);
* only what the user SAW answers them: an assistant text counts when it came without tool calls (a text reply, shown in
  the main chat); text written next to tool calls is not shown to the user and is no answer.

Never raises into the caller.
"""
import itertools
import logging
import re
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

USER_MESSAGE_KEY = "from_user"
USER_MESSAGE_ID_KEY = "user_message_id"   # Round 6d: not 'message_id' - the user's message is no message between agents
ANSWERED_BY_KEY = "answered_by"           # Round 6e: what the framework showed the user for this message (a plan card)
WAITING_ATTR = "_user_waiting"   # Round 6c: the user's last message, kept on the Admin AI (the history may drop it)
FRAMEWORK_NOTICE_TYPE = "framework_notice"   # a framework message for the user's main chat (static/js/handlers.js)
QUOTE_CHARS = 160
ERROR_CHARS = 240
_THINK_RE = re.compile(r"<think>.*?(?:</think>|$)", re.IGNORECASE | re.DOTALL)


_USER_MESSAGE_SEQUENCE = itertools.count(1)


def user_message(text: str) -> Dict[str, Any]:
    """The history entry of a message the user typed.
    Round 6f fix: the id is unique - two messages in the same millisecond had the same 'user_<ms>' id, and the second was
    taken for the first (already answered or told about: no silent-turn check for it)."""
    return {"role": "user", "content": text, USER_MESSAGE_KEY: True,
            USER_MESSAGE_ID_KEY: f"user_{int(time.time() * 1000)}_{next(_USER_MESSAGE_SEQUENCE)}"}


def is_user_message(message: Any) -> bool:
    """Round 6d: True for a message the user typed (also one saved by Rounds 6b / 6c with a 'message_id')."""
    return isinstance(message, dict) and message.get("role") == "user" and bool(message.get(USER_MESSAGE_KEY))


def _message_id(message: Dict[str, Any]) -> Optional[str]:
    """The id of a typed message; a history saved by Rounds 6b / 6c kept it as 'message_id'."""
    value = message.get(USER_MESSAGE_ID_KEY) or message.get("message_id")
    return str(value) if value else None


def _visible_text(content: Any) -> str:
    return _THINK_RE.sub("", content).strip() if isinstance(content, str) else ""


def _answers_user(message: Dict[str, Any]) -> bool:
    role = message.get("role")
    if role == "assistant":
        # Round 6d: text next to tool calls is not shown to the user (internal comms only) - no answer. 2026-12-02 12:46:19
        # the welcome came with a mark_message_read call: the user saw nothing, and this counted it as answered.
        return bool(_visible_text(message.get("content"))) and not message.get("tool_calls")
    if role == "tool":
        from src.agents.tool_activity import delivered_to_user
        return delivered_to_user([message])
    return False


def pending_user_message(history: Any, waiting: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """
    The user's last message when nothing answered it yet (no text reply, no send_message to the user), else None.
    Round 6c: `waiting` - the user's last message as the Admin AI keeps it (WAITING_ATTR); it is pending when no answer
    follows its place in the history (its mark_message_read result) or the history no longer shows where it was.
    """
    try:
        for message in reversed(list(history or [])):
            if not isinstance(message, dict):
                continue
            if _answers_user(message):
                return None
            if message.get("role") == "user" and message.get(USER_MESSAGE_KEY):
                if message.get(ANSWERED_BY_KEY):
                    return None  # Round 6e: answered by what the framework showed the user (answered_by_framework)
                return waiting if waiting is not None else message  # the latest the user typed
            if waiting is not None and _marks_read(message, waiting):
                return waiting
        return waiting
    except Exception as err:
        logger.debug(f"user_answer: could not read the history: {err}")
    return None


def pending_for(agent: Any) -> Optional[Dict[str, Any]]:
    """Round 6c: the user's unanswered message of this Admin AI (see pending_user_message); a message found answered is
    forgotten."""
    waiting = getattr(agent, WAITING_ATTR, None)
    message = pending_user_message(getattr(agent, "message_history", None),
                                   waiting if isinstance(waiting, dict) else None)
    if message is None and waiting is not None:
        try:
            setattr(agent, WAITING_ATTR, None)
        except Exception:
            pass
    return message


def answered_by_framework(agent: Any, what: str) -> bool:
    """
    Round 6e: the user's last typed message was answered by something the framework showed them for the Admin AI - the
    project plan card ('project_pending_approval') of its project_creation workflow, the card of project_update. Nothing
    of that is in the Admin AI's history as a text reply, so 2026-12-02 14:15:26 its plan counted as no answer: it got
    "Your turn ended without an answer", switched itself to 'work' and began writing the game PM1 was to build (refused
    twice), and at 14:17:15 the user was told the Admin AI had not answered - with the plan on the screen.
    Marks the message (ANSWERED_BY_KEY) and forgets the waiting one; True when there was one.
    """
    try:
        setattr(agent, WAITING_ATTR, None)
        for message in reversed(list(getattr(agent, "message_history", None) or [])):
            if isinstance(message, dict) and message.get("role") == "user" and message.get(USER_MESSAGE_KEY):
                message[ANSWERED_BY_KEY] = str(what or "framework")
                return True
    except Exception as err:
        logger.debug(f"user_answer: could not mark the user's message answered: {err}")
    return False


def _marks_read(message: Dict[str, Any], waiting: Dict[str, Any]) -> bool:
    """Round 6c: the mark_message_read result for the user's message (it stands where the message stood)."""
    message_id = _message_id(waiting)
    return bool(message_id) and message.get("role") == "tool" and message.get("name") == "mark_message_read" \
        and f"'{message_id}'" in str(message.get("content") or "")


def _messages_after(history: Any, message: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = [m for m in (history or []) if isinstance(m, dict)]
    for index in range(len(items) - 1, -1, -1):
        if items[index] is message or _marks_read(items[index], message):
            return items[index + 1:]
    return []


def _quote(text: Any, limit: int = QUOTE_CHARS) -> str:
    flat = " ".join(str(text or "").split())
    return flat if len(flat) <= limit else flat[:limit - 3].rstrip() + "..."


def tool_calls_since(history: Any, message: Dict[str, Any]) -> int:
    return sum(1 for m in _messages_after(history, message) if m.get("role") == "tool")


def last_failure_since(history: Any, message: Dict[str, Any]) -> Optional[str]:
    """'tool_name: first lines of its result' for the last failed tool call after the user's message, or None."""
    from src.agents.tool_activity import is_tool_result_failure
    for item in reversed(_messages_after(history, message)):
        if item.get("role") != "tool":
            continue
        name, content = item.get("name"), item.get("content")
        if is_tool_result_failure(name, content):
            return f"{name or 'a tool'}: {_quote(content, ERROR_CHARS)}"
    return None


def silent_turn_note(message: Dict[str, Any]) -> str:
    return ("[Framework Note]: Your turn ended without an answer to the user's message: \""
            f"{_quote(message.get('content'))}\". The user sees nothing of your tool calls. Write your answer to the user now "
            "as text: what you did, what you found, and what is in the way if it did not work (the error). You may use "
            "more tools after that.")


def user_waiting_note(message: Dict[str, Any], calls: int) -> str:
    return ("[Framework Watchdog Intervention]: The user is still waiting for your answer to: \""
            f"{_quote(message.get('content'))}\" ({calls} tool call(s) so far). Carry on if you need more tool calls; "
            "whenever you have a result, or something is in your way, tell the user in a short text reply.")


def silent_turn_user_notice(history: Any, message: Dict[str, Any]) -> str:
    calls = tool_calls_since(history, message)
    text = (f"⚠️ The Admin AI ended its turn without answering your message \"{_quote(message.get('content'), 80)}\" "
            f"({calls} tool call(s)).")
    failure = last_failure_since(history, message)
    if failure:
        text += f" The last one that failed - {failure}"
    return text + " You can ask again or rephrase it; the internal comms panel shows its tool calls."


def _key(message: Dict[str, Any]) -> str:
    return _message_id(message) or _quote(message.get("content"), 200)


async def after_silent_turn(manager: Any, agent: Any) -> Optional[str]:
    """
    At the end of an Admin AI turn: 'nudged' (one more turn needed - the note is in its history), 'told_user' (the notice
    went to the main chat) or None (the user's message is answered, or both were done already for it).
    """
    try:
        history = getattr(agent, "message_history", None)
        message = pending_for(agent)
        if message is None:
            return None
        done = getattr(agent, "_silent_turn_steps", None)
        if not isinstance(done, dict):
            done = {}
            agent._silent_turn_steps = done
        key = _key(message)
        step = done.get(key)
        if step is None:
            done[key] = "nudged"
            history.append({"role": "system", "content": silent_turn_note(message)})
            logger.warning(f"user_answer: '{agent.agent_id}' ended its turn without answering the user - one more turn.")
            return "nudged"
        if step == "nudged":
            done[key] = "told_user"
            notice = silent_turn_user_notice(history, message)
            send = getattr(manager, "send_to_ui", None)
            if send is not None:
                await send({"type": FRAMEWORK_NOTICE_TYPE, "agent_id": "system", "content": notice})
            history.append({"role": "system", "content": "[Framework Record]: The user was told that your turn ended "
                                                         "without an answer to their message."})
            logger.warning(f"user_answer: '{agent.agent_id}' ended a second turn without answering - told the user: {notice}")
            return "told_user"
    except Exception as err:
        logger.error(f"user_answer: checking the end of the turn of '{getattr(agent, 'agent_id', '?')}' failed: {err}")
    return None
