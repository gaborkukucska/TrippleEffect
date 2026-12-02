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
* when the Admin AI's turn ends while the message is pending, the framework gives it ONE more turn with
  silent_turn_note(); if that turn ends silent too, the user gets ONE notice in the main chat (silent_turn_user_notice():
  their message, how many tool calls were made, the last failed one) - per user message, never more;
* the cycles watchdog does not send an Admin AI that is answering the user to standby: it reminds it that the user is
  waiting (user_waiting_note()) and lets it carry on.

Never raises into the caller.
"""
import logging
import re
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

USER_MESSAGE_KEY = "from_user"
FRAMEWORK_NOTICE_TYPE = "framework_notice"   # a framework message for the user's main chat (static/js/handlers.js)
QUOTE_CHARS = 160
ERROR_CHARS = 240
_THINK_RE = re.compile(r"<think>.*?(?:</think>|$)", re.IGNORECASE | re.DOTALL)


def user_message(text: str) -> Dict[str, Any]:
    """The history entry of a message the user typed."""
    return {"role": "user", "content": text, USER_MESSAGE_KEY: True,
            "message_id": f"user_{int(time.time() * 1000)}"}


def _visible_text(content: Any) -> str:
    return _THINK_RE.sub("", content).strip() if isinstance(content, str) else ""


def _answers_user(message: Dict[str, Any]) -> bool:
    role = message.get("role")
    if role == "assistant":
        return bool(_visible_text(message.get("content")))
    if role == "tool":
        from src.agents.tool_activity import delivered_to_user
        return delivered_to_user([message])
    return False


def pending_user_message(history: Any) -> Optional[Dict[str, Any]]:
    """The user's last message when nothing answered it yet (no text reply, no send_message to the user), else None."""
    try:
        for message in reversed(list(history or [])):
            if not isinstance(message, dict):
                continue
            if _answers_user(message):
                return None
            if message.get("role") == "user" and message.get(USER_MESSAGE_KEY):
                return message
    except Exception as err:
        logger.debug(f"user_answer: could not read the history: {err}")
    return None


def _messages_after(history: Any, message: Dict[str, Any]) -> List[Dict[str, Any]]:
    items = [m for m in (history or []) if isinstance(m, dict)]
    for index in range(len(items) - 1, -1, -1):
        if items[index] is message:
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
    return str(message.get("message_id") or _quote(message.get("content"), 200))


async def after_silent_turn(manager: Any, agent: Any) -> Optional[str]:
    """
    At the end of an Admin AI turn: 'nudged' (one more turn needed - the note is in its history), 'told_user' (the notice
    went to the main chat) or None (the user's message is answered, or both were done already for it).
    """
    try:
        history = getattr(agent, "message_history", None)
        message = pending_user_message(history)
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
