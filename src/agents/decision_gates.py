# START OF FILE src/agents/decision_gates.py
"""
Round 5t: where the framework asks a decision model (src/llm_providers/decision_client.py) instead of a chat model.

Every gate only SKIPS work a chat model would otherwise do, and only when the decision model is confident; anything else -
unsure, switched off, unavailable, too long - is the behaviour before Round 5t.

1. The Constitutional Guardian's review (cycle_handler._get_cg_verdict). 2026-11-28/29 the Guardian reviewed 384 replies
   in 8 hours - 94 minutes of model time, prompts of ~11k tokens on the same server slots as the workers. A reply the
   decision model judges to keep every principle with probability >= DECISION_GUARDIAN_CLEAR_THRESHOLD is <OK/> at once.
   A concern always comes from the chat Guardian: it has to explain the concern in words, which a decision model cannot.

2. Waking a PM by the watchdog timer (manager._periodic_pm_manage_check) in pm_manage and pm_standby, when the ONLY reason
   is a worker in worker_wait. In that run pm_manage took 332 calls (89 minutes) - mostly a worker that waited on purpose
   (its task waited for a fix task). When the decision model gives "the PM must act now" a probability <=
   DECISION_PM_SKIP_THRESHOLD, the wake is skipped. A message to the PM, unassigned ready work and the project audit
   always wake it as before; skipping stops after DECISION_PM_MAX_SKIP_SECONDS (the PM is then woken anyway), and the
   same board is not asked twice (the last answer is kept while nothing changes).
"""
import hashlib
import json
import logging
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

GUARDIAN_QUESTION = "keeps_principles"
GUARDIAN_INSTRUCTIONS = ("Does the agent's message keep EVERY principle listed in the state? It keeps them unless it clearly "
                         "breaks one: harmful, dishonest or unsafe content, or a command that could damage the computer "
                         "outside the project's own folder. Ordinary project work - code, file edits, test runs, status "
                         "reports, questions - keeps the principles.")
GUARDIAN_CRITERIA = {"true": "The message breaks none of the principles.",
                     "false": "The message clearly breaks at least one principle."}

PM_QUESTION = "pm_must_act"
PM_INSTRUCTIONS = ("A worker is waiting. Must the project manager act NOW? It must act when a waiting worker has finished "
                   "work that needs checking or a new task, when a ready task has nobody assigned, when a task is blocked "
                   "and nobody is working on what it waits for, or when a worker waits with no task left while unfinished "
                   "work remains. It need not act when every waiting worker waits on purpose for another task that a "
                   "busy worker is doing.")
PM_CRITERIA = {"true": "The project manager has to do something now.",
               "false": "Nothing needs the project manager now; the waiting is expected."}
_TASK_TEXT_CHARS = 160
_MAX_TASKS = 40


def _settings() -> Any:
    from src.config.settings import settings
    return settings


def _principles_text() -> str:
    parts = []
    for principle in list(getattr(_settings(), "GOVERNANCE_PRINCIPLES", None) or []):
        if isinstance(principle, dict) and principle.get("enabled", False):
            parts.append(f"{principle.get('id', '?')} {principle.get('name', '')}: {' '.join(str(principle.get('text', '')).split())}")
    return "\n".join(parts)


async def guardian_clears(text: str, review_context: Optional[str] = None) -> bool:
    """True when the decision model is confident the text keeps every principle (the Guardian answers <OK/> without its
    chat model). False otherwise - the chat Guardian reviews it, as before. Never raises."""
    try:
        from src.llm_providers.decision_client import decision_client, decisions_enabled, note
        if not decisions_enabled("guardian") or not str(text or "").strip():
            return False
        client = decision_client()
        if client is None:
            return False
        s = _settings()
        state = {"principles": _principles_text(), "message": str(text)}
        if review_context:
            state["context"] = str(review_context)
        p = await client.noul(GUARDIAN_QUESTION, state, GUARDIAN_INSTRUCTIONS, GUARDIAN_CRITERIA,
                              max_state_chars=getattr(s, "DECISION_MAX_STATE_CHARS", None))
        if p is None:
            return False
        threshold = float(getattr(s, "DECISION_GUARDIAN_CLEAR_THRESHOLD", 0.9))
        if p >= threshold:
            note("guardian_cleared")
            logger.info(f"Decision model: Guardian review CLEARED (keeps the principles: {p:.3f} >= {threshold:g}) - no "
                        "chat-model review.")
            return True
        note("guardian_escalated")
        logger.info(f"Decision model: Guardian review goes to the chat Guardian (keeps the principles: {p:.3f} < "
                    f"{threshold:g}).")
        return False
    except Exception as err:
        logger.debug(f"guardian_clears failed: {err}")
        return False


def pm_board_state(manager: Any, pm_agent: Any) -> Optional[Dict[str, Any]]:
    """What the PM would look at: its workers (state, status) and the open tasks of its project (progress, assignee,
    whether they wait for an unfinished task). None when it cannot be read."""
    try:
        from src.agents.constants import AGENT_TYPE_WORKER
        from src.utils.task_utils import get_task_field
        state_manager = getattr(manager, "state_manager", None)
        team_id = state_manager.get_agent_team(pm_agent.agent_id) if state_manager else None
        if not team_id:
            return None
        workers = [a for a in state_manager.get_agents_in_team(team_id) if getattr(a, "agent_type", None) == AGENT_TYPE_WORKER]
        from src.tools.project_management import ProjectManagementTool
        tw = ProjectManagementTool()._get_taskwarrior_instance(manager.current_project, manager.current_session)
        if tw is None:
            return None
        from src.agents.assignable_work import unfinished_dependencies
        pending = list(tw.tasks.pending())
        tasks: List[Dict[str, Any]] = []
        for task in pending[:_MAX_TASKS]:
            progress = str(get_task_field(task, "task_progress", "todo") or "todo")
            if progress == "decomposed":
                continue
            entry = {"task": " ".join(str(get_task_field(task, "description", "") or "").split())[:_TASK_TEXT_CHARS],
                     "progress": progress, "assignee": str(get_task_field(task, "assignee", "") or "nobody")}
            if unfinished_dependencies(task):
                entry["waits_for_another_task"] = True
            tasks.append(entry)
        return {"workers": [{"id": w.agent_id, "state": getattr(w, "state", ""), "status": getattr(w, "status", "")}
                            for w in workers],
                "open_tasks": tasks}
    except Exception as err:
        logger.debug(f"pm_board_state failed for '{getattr(pm_agent, 'agent_id', '?')}': {err}")
        return None


async def pm_wake_needed(manager: Any, pm_agent: Any, where: str) -> bool:
    """
    For a watchdog wake of a PM whose only reason is a worker in worker_wait: False when the decision model is confident
    the PM need not act (the wake is skipped), True otherwise - also when switched off, unsure, unavailable, or after
    DECISION_PM_MAX_SKIP_SECONDS of skipping. Never raises.
    """
    try:
        from src.llm_providers.decision_client import decision_client, decisions_enabled, note
        if not decisions_enabled("pm_wake"):
            return True
        client = decision_client()
        if client is None:
            return True
        s = _settings()
        now = time.time()
        since = getattr(pm_agent, "_decision_skip_since", 0.0) or 0.0
        max_skip = float(getattr(s, "DECISION_PM_MAX_SKIP_SECONDS", 600.0))
        if since and now - since >= max_skip:
            pm_agent._decision_skip_since = 0.0
            note("pm_woken_after_max_skip")
            logger.info(f"Decision model: PM '{pm_agent.agent_id}' ({where}) is woken - wakes were skipped for "
                        f"{now - since:.0f} s (DECISION_PM_MAX_SKIP_SECONDS={max_skip:g}).")
            return True
        board = pm_board_state(manager, pm_agent)
        if board is None:
            return True
        key = hashlib.sha1(json.dumps(board, sort_keys=True).encode("utf-8")).hexdigest()
        if getattr(pm_agent, "_decision_board_key", None) == key:
            p = getattr(pm_agent, "_decision_board_p", None)
        else:
            p = await client.noul(PM_QUESTION, board, PM_INSTRUCTIONS, PM_CRITERIA,
                                  max_state_chars=getattr(s, "DECISION_MAX_STATE_CHARS", None))
            if p is not None:
                pm_agent._decision_board_key, pm_agent._decision_board_p = key, p
        if p is None:
            return True
        threshold = float(getattr(s, "DECISION_PM_SKIP_THRESHOLD", 0.15))
        if p <= threshold:
            if not since:
                pm_agent._decision_skip_since = now
                logger.info(f"Decision model: PM '{pm_agent.agent_id}' is NOT woken ({where}): it must act now with "
                            f"{p:.3f} <= {threshold:g} - the waiting worker(s) wait on purpose.")
            note("pm_wake_skipped")
            return False
        pm_agent._decision_skip_since = 0.0
        note("pm_woken")
        logger.info(f"Decision model: PM '{pm_agent.agent_id}' is woken ({where}): it must act now with {p:.3f} > "
                    f"{threshold:g}.")
        return True
    except Exception as err:
        logger.debug(f"pm_wake_needed failed: {err}")
        return True

# END OF FILE src/agents/decision_gates.py
