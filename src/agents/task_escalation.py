# START OF FILE src/agents/task_escalation.py
"""
A worker that is forced to report again and again on the same task (Round 3d).

2026-10-23 12:43-15:12 (Multiplayer_Snake_Game, qwen3.5:4b): W1 worked on ONE task ("Fix failing unit tests in
tests/test_gameLogic.js") for two and a half hours. The framework forced it into worker_report 11 times after three failed
cycles and 7 times for a loop; each time W1 sent PM1 the same status ("14 passed, 13 failed ... the mock doesn't match"),
PM1 answered with advice and W1 went back to the same edits. Nobody saw that the task itself could not succeed as written
(the test file tested its own copy of the code). Every FORCED_REPORTS_BEFORE_ESCALATION-th forced report on the same task,
the Guardian sends the PM a message with the facts, asking for a different decision than "keep going".

Round 5x: a ladder, and refusals count too. 2026-12-01 17:08-18:55 W2 could not finish "Write pytest tests for client game
mechanics in tests/test_client/test_client.py" (the client is JavaScript): its "finished" was refused 10 times, it was
forced to report 6 times, PM1 was told twice and went back to advising - and nobody else heard of it until the user
stopped the run. Now a task is STUCK once more each time its worker is forced to report on it, and each time its
"finished" is refused for a problem it was already refused for. At ESCALATION_LADDER's counts the Guardian tells the
worker's PM (2), then the Admin AI (4), then the user (6, again every USER_REMINDER_EVERY more) - a notice in the UI; the
other agents keep working. The framework states the facts; deciding what to do with the task is theirs.

Round 5y: a rung waits for the one before it. 2026-12-01 20:17-20:21 W2's "finished" was refused 6 times in 4 minutes for
the same missing package.json: PM1 was told at 20:17:49 and created the right task 27 s later (20:18:16), yet the Admin
AI was told at 20:19:12 and the user at 20:21:21 - before the PM's fix could be done (W2's task was finished at 20:27).
After a rung, the next one is reached only when the task is still stuck - another strike - at least
ESCALATION_MIN_GAP_SECONDS after it; strikes in between are counted, and the ladder climbs at the first strike after the
gap (also for the user's reminders).

Round 6f: the user's rung PAUSES the whole system and shows a decision card (CGEscalation.start_stuck_review), like a
Guardian concern that reached the user. 2026-12-02 19:08:49 and 19:12:11 W1's and W2's notices came as plain text in the
main chat and every agent went on - W3 was refused for the same 404 six more times. The user answers on the card (tell
the Admin AI, keep going, stop the worker) or by typing in the chat (AgentManager.resolve_stuck_task).
"""
import logging
import time
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

ESCALATION_LADDER = ((2, "pm"), (4, "admin"), (6, "user"))  # Round 5x (the user chose 2 / 4 / 6)
USER_REMINDER_EVERY = 6
ESCALATION_MIN_GAP_SECONDS = 600.0  # Round 5y: time for the party told to act before the next one is told
FORCED_REPORTS_BEFORE_ESCALATION = ESCALATION_LADDER[0][0]
_COUNTS_ATTR = "_forced_reports_by_task"
_REFUSALS_ATTR = "_refusal_texts_by_task"
_LADDER_ATTR = "_escalation_ladder_by_task"
# Round 6h: the stuck tasks the Admin AI was told about (task id -> facts), so it can hand one to the user as a decision card
ASK_USER_ACTION = "ask_user_about_stuck_task"
_AT_ADMIN: Dict[str, Dict[str, Any]] = {}


def _now() -> float:
    return time.monotonic()


def next_rung(agent: Any, task_id: str, count: int) -> Optional[str]:
    """
    Round 5y: who is told now that the task was stuck `count` times - "pm", "admin", "user" or None. A rung is reached at
    its count of ESCALATION_LADDER (the PM at once), the next ones only ESCALATION_MIN_GAP_SECONDS or more after the rung
    before; after the user, again every USER_REMINDER_EVERY strikes and the same gap.
    """
    ladders = getattr(agent, _LADDER_ATTR, None)
    if not isinstance(ladders, dict):
        ladders = {}
        setattr(agent, _LADDER_ATTR, ladders)
    state = ladders.setdefault(task_id, {"level": 0, "at": None, "count": 0})
    now = _now()
    if state["at"] is not None and now - state["at"] < ESCALATION_MIN_GAP_SECONDS:
        return None
    level = state["level"]
    if level < len(ESCALATION_LADDER):
        at, rung = ESCALATION_LADDER[level]
        if count < at:
            return None
    else:
        if count - state["count"] < USER_REMINDER_EVERY:
            return None
        rung = "user"
    state.update(level=min(level + 1, len(ESCALATION_LADDER)), at=now, count=count)
    return rung


def _strike(agent: Any, task_id: str) -> Tuple[str, int, Optional[str]]:
    counts = getattr(agent, _COUNTS_ATTR, None)
    if not isinstance(counts, dict):
        counts = {}
        setattr(agent, _COUNTS_ATTR, counts)
    counts[task_id] = counts.get(task_id, 0) + 1
    return task_id, counts[task_id], next_rung(agent, task_id, counts[task_id])


def current_task_of(agent: Any) -> Optional[str]:
    """
    The worker's current task id. Round 3e: when the id was cleared, the id last seen (else the injected task description).
    2026-10-23 18:15-18:44 W3 was forced to report 3 times on Kick-off Task 9 and nothing was escalated: PM1 had marked the
    task finished at 18:41, the prompt assembler then cleared W3's task ids, and the 3rd report was not counted.
    """
    task_id = getattr(agent, "active_task_id", None) or getattr(agent, "current_task_id", None)
    if task_id:
        try:
            agent._escalation_task_key = str(task_id)
        except Exception:
            pass
        return str(task_id)
    last = getattr(agent, "_escalation_task_key", None)
    if last:
        return str(last)
    description = " ".join(str(getattr(agent, "_injected_task_description", "") or "").split())
    return f"task: {description[:120]}" if description else None


def record_forced_report(agent: Any) -> Optional[Tuple[str, int, str]]:
    """
    Counts one forced report of the worker on its current task as a time the task was stuck. Returns (task_id, count,
    rung) when someone must be told (next_rung), else None. Never raises.
    """
    try:
        task_id = current_task_of(agent)
        if not task_id:
            logger.info(f"task_escalation: '{getattr(agent, 'agent_id', '?')}' was forced to report, but its task is unknown.")
            return None
        task_id, count, rung = _strike(agent, task_id)
        logger.info(f"task_escalation: '{getattr(agent, 'agent_id', '?')}' forced to report on {task_id}: stuck {count}x.")
        if rung:
            return task_id, count, rung
    except Exception as err:
        logger.debug(f"record_forced_report failed: {err}")
    return None


def record_refusal(agent: Any, task_id: str, problem: str) -> Optional[Tuple[str, int, str]]:
    """
    Round 5x: one refused "finished" of the worker's task. A refusal for a problem the task was already refused for is a
    time the task was stuck (a new problem is progress, not a strike). Returns (task_id, count, rung) when someone must be
    told, else None. Never raises.
    """
    try:
        if not task_id:
            return None
        key = " ".join(str(problem or "").split())[:300]
        seen = getattr(agent, _REFUSALS_ATTR, None)
        if not isinstance(seen, dict):
            seen = {}
            setattr(agent, _REFUSALS_ATTR, seen)
        texts = seen.setdefault(str(task_id), set())
        if key not in texts:
            texts.add(key)
            return None
        task_id, count, rung = _strike(agent, str(task_id))
        logger.info(f"task_escalation: '{getattr(agent, 'agent_id', '?')}' refused again for the same problem on "
                    f"{task_id}: stuck {count}x.")
        if rung:
            return task_id, count, rung
    except Exception as err:
        logger.debug(f"record_refusal failed: {err}")
    return None


def forced_report_count(agent: Any, task_id: Optional[str] = None) -> int:
    counts = getattr(agent, _COUNTS_ATTR, None)
    task_id = task_id or current_task_of(agent)
    return counts.get(task_id, 0) if isinstance(counts, dict) and task_id else 0


def supervisor_of(manager: Any, agent: Any) -> Optional[str]:
    """The PM of the worker's team, or None."""
    try:
        from src.agents.constants import AGENT_TYPE_PM
        state_manager = getattr(manager, "state_manager", None)
        team_id = state_manager.get_agent_team(agent.agent_id) if state_manager else None
        if not team_id:
            return None
        for member in state_manager.get_agents_in_team(team_id) or []:
            if getattr(member, "agent_type", None) == AGENT_TYPE_PM:
                return getattr(member, "agent_id", None)
    except Exception as err:
        logger.debug(f"supervisor_of failed: {err}")
    return None


def _task_text(agent: Any, task_id: str, description: str = "") -> str:
    description = " ".join(str(description or getattr(agent, "_injected_task_description", "") or "").split())
    if len(description) > 200:
        description = description[:197] + "..."
    return f"task {task_id}" + (f" ('{description}')" if description else "")


STUCK_MEANING = "forced to stop and report, or its 'finished' refused for a problem it had been refused for before"


def escalation_message(agent: Any, task_id: str, count: int, last_error: str = "", description: str = "") -> str:
    """The Guardian's message to the PM about a worker stuck `count` times on one task (Round 5x: forced reports and
    repeated refusals)."""
    task_text = _task_text(agent, task_id, description)
    error_text = f"\nIts last error: {last_error}" if last_error else ""
    return (
        f"[Framework Escalation] {agent.agent_id} has been STUCK {count} times on {task_text} ({STUCK_MEANING})."
        f"{error_text}\n"
        "Your advice so far has not changed the outcome, so do NOT just tell it to keep going. Decide ONE of these:\n"
        f"1. The task cannot succeed as written: change it (project_management modify_task with a new, smaller description "
        f"of the FIRST concrete step and the file(s)), then tell {agent.agent_id} exactly what changed.\n"
        "2. Something it depends on is missing or broken (e.g. a file that must export functions, a package missing from "
        "package.json, a test that tests a copy of the code): create a task for THAT problem first.\n"
        f"3. Send {agent.agent_id} ONE concrete different approach (a different tool or file, the exact change to make) - not "
        "the same explanation again.\n"
        "If it stays stuck, the Admin AI and then the user are told."
    )


def admin_escalation_message(agent: Any, task_id: str, count: int, pm_id: Optional[str], last_error: str = "",
                             description: str = "") -> str:
    """Round 5x: the Guardian's message to the Admin AI when the PM's decision did not unstick the task."""
    error_text = f"\nThe last problem: {last_error}" if last_error else ""
    pm_text = f"Its PM {pm_id} was told and" if pm_id else "It has no PM, and"
    return (f"[Framework Escalation] {agent.agent_id} is STUCK on {_task_text(agent, task_id, description)}: {count} times "
            f"({STUCK_MEANING}). {pm_text} the task is still stuck.{error_text}\n"
            f"Decide what happens to this task: tell {pm_id or 'the PM'} what to change (the task's description or files, "
            "who works on it, or to cancel it). If the USER has to decide, call system_help with action "
            f"'{ASK_USER_ACTION}' and task_id '{task_id}' (and a short 'reason'): the user gets a decision card and ALL "
            "agents pause until they answer. Do NOT ask the user in a text reply - that shows no card and pauses nothing. "
            "If the task stays stuck, the user is asked anyway.")


def user_notice(agent: Any, task_id: str, count: int, pm_id: Optional[str], last_error: str = "",
                description: str = "", paused: bool = False) -> str:
    """Round 5x: the notice the user sees when the PM and the Admin AI did not unstick the task.
    Round 6f: 'paused' - it comes as a decision card and the whole system waits for the user."""
    error_text = f" The last problem: {last_error}" if last_error else ""
    head = (f"[Needs your decision] {agent.agent_id} is STUCK on {_task_text(agent, task_id, description)}: {count} times "
            f"({STUCK_MEANING}). {pm_id or 'Its PM'} and the Admin AI were told; it is still stuck.{error_text}")
    if paused:
        return (f"{head} All agents are PAUSED until you decide: tell the Admin AI what to do with this task (change it, "
                f"drop it, or a hint), let the team keep going, or stop {agent.agent_id}.")
    return f"{head} The other agents keep working. Tell the Admin AI what to do with this task (change it, drop it, or a hint)."


async def escalate(manager: Any, agent: Any, task_id: str, count: int, rung: str, last_error: str = "",
                   description: str = "") -> Optional[str]:
    """
    Round 5x: tells the rung's party that the worker's task is stuck: "pm" - its PM, "admin" - the Admin AI, "user" - a
    decision card in the UI that pauses the system (Round 6f; a plain notice when there is no CGEscalation). Returns whom
    it told ("PM1", "admin_ai", "user") or None. Never raises.
    """
    try:
        from src.agents.constants import BOOTSTRAP_AGENT_ID, CONSTITUTIONAL_GUARDIAN_AGENT_ID
        pm_id = supervisor_of(manager, agent)
        error = " ".join(str(last_error or "").split())[:400]
        handler = getattr(manager, "interaction_handler", None)
        if rung == "pm":
            if not pm_id or handler is None:
                logger.info(f"task_escalation: '{agent.agent_id}' stuck {count}x on {task_id}; no PM to tell.")
                return None
            await handler.route_and_activate_agent_message(
                sender_id=CONSTITUTIONAL_GUARDIAN_AGENT_ID, target_identifier=pm_id,
                message_content=escalation_message(agent, task_id, count, error, description))
            logger.warning(f"task_escalation: '{agent.agent_id}' stuck {count}x on {task_id} - told its PM '{pm_id}'.")
            return pm_id
        if rung == "admin":
            if handler is None or BOOTSTRAP_AGENT_ID not in (getattr(manager, "agents", None) or {}):
                logger.info(f"task_escalation: '{agent.agent_id}' stuck {count}x on {task_id}; no Admin AI to tell.")
                return None
            _AT_ADMIN[str(task_id)] = {"agent_id": agent.agent_id, "count": count, "pm_id": pm_id, "error": error,
                                       "description": description}  # Round 6h: ask_user_about_stuck_task finds it
            await handler.route_and_activate_agent_message(
                sender_id=CONSTITUTIONAL_GUARDIAN_AGENT_ID, target_identifier=BOOTSTRAP_AGENT_ID,
                message_content=admin_escalation_message(agent, task_id, count, pm_id, error, description))
            logger.warning(f"task_escalation: '{agent.agent_id}' stuck {count}x on {task_id} - told the Admin AI.")
            return BOOTSTRAP_AGENT_ID
        if rung == "user":
            pause = getattr(manager, "cg_escalation", None)
            pauses = pause is not None and hasattr(pause, "start_stuck_review")
            text = user_notice(agent, task_id, count, pm_id, error, description, paused=pauses)
            _AT_ADMIN.pop(str(task_id), None)  # Round 6h: it is the user's now
            if pauses:
                # Round 6f: a decision card like a Guardian concern's, and the whole system waits for it
                await pause.start_stuck_review(agent, task_id, text, pm_id=pm_id,
                                               description=_task_text(agent, task_id, description))
            else:
                send = getattr(manager, "send_to_ui", None)
                if send is not None:
                    # Round 6b: in the main chat (a 'system_event' was shown only in the internal comms panel)
                    await send({"type": "framework_notice", "agent_id": "system", "message": text, "content": text})
            logger.warning(f"task_escalation: '{agent.agent_id}' stuck {count}x on {task_id} - told the USER: {text}")
            return "user"
    except Exception as err:
        logger.error(f"task_escalation: telling '{rung}' about '{getattr(agent, 'agent_id', '?')}' failed: {err}")
    return None


async def ask_user(manager: Any, task_id: Any = None, reason: Any = None) -> Tuple[bool, str]:
    """
    Round 6h: the Admin AI hands a stuck task it was told about to the USER - the decision card of the ladder's user rung
    (CGEscalation.start_stuck_review: the whole system pauses until the user answers), at once instead of 6 strikes later.
    2026-12-03 ~21:45 W2's task reached the Admin AI ("... or ask the user"); it asked in its chat reply - plain text, no
    card, nothing paused. `task_id`: the id from the escalation (a prefix of 8+ characters is enough; may be left out when
    one task waits). The ladder of that task is then at the user's rung (no second card at strike 6).
    Returns (True, the tool's answer) or (False, why not).
    """
    wanted = str(task_id or "").strip()
    open_ids = list(_AT_ADMIN)
    if wanted:
        matches = [tid for tid in open_ids if tid == wanted or (len(wanted) >= 8 and tid.startswith(wanted))]
    else:
        matches = open_ids if len(open_ids) == 1 else []
    if len(matches) != 1:
        listed = ", ".join(f"'{tid}' ({_AT_ADMIN[tid]['agent_id']})" for tid in open_ids) or "none"
        return False, (f"No stuck task {'with the id ' + repr(wanted) if wanted else 'was named'} to hand to the user. "
                       f"Stuck tasks you were told about: {listed}. Give its task_id.")
    found = matches[0]
    facts = _AT_ADMIN[found]
    worker = (getattr(manager, "agents", None) or {}).get(facts["agent_id"])
    pause = getattr(manager, "cg_escalation", None)
    if worker is None or pause is None or not hasattr(pause, "start_stuck_review"):
        return False, f"The decision card cannot be shown now ({facts['agent_id']} is gone or the UI cannot pause)."
    text = user_notice(worker, found, facts["count"], facts["pm_id"], facts["error"], facts["description"], paused=True)
    why = " ".join(str(reason or "").split())[:300]
    if why:
        text = f"{text} The Admin AI asks you: {why}"
    await pause.start_stuck_review(worker, found, text, pm_id=facts["pm_id"],
                                   description=_task_text(worker, found, facts["description"]))
    _AT_ADMIN.pop(found, None)
    ladders = getattr(worker, _LADDER_ATTR, None)
    if isinstance(ladders, dict):  # the user rung is reached: the next card only after USER_REMINDER_EVERY more strikes
        state = ladders.setdefault(found, {"level": 0, "at": None, "count": 0})
        counts = getattr(worker, _COUNTS_ATTR, None) or {}
        state.update(level=len(ESCALATION_LADDER), at=_now(), count=counts.get(found, facts["count"]))
    logger.warning(f"task_escalation: the Admin AI handed '{facts['agent_id']}'s stuck task {found} to the USER.")
    return True, (f"The user now sees a decision card for {facts['agent_id']}'s stuck task, and ALL agents are paused until "
                  "they answer (tell you what to do, keep going, or stop the worker). Their answer comes to you as a "
                  "message. Do NOT ask them in a reply as well: end your turn now.")


def clear_admin_escalations() -> None:
    """For tests."""
    _AT_ADMIN.clear()

# END OF FILE src/agents/task_escalation.py
