# START OF FILE src/agents/cycle_components/next_step_scheduler.py
import logging
import asyncio
import re
import time
from typing import TYPE_CHECKING, Any, Optional
import json # <<< --- ADDED IMPORT ---

from src.agents.constants import (
    AGENT_STATUS_IDLE, AGENT_STATUS_ERROR,
    AGENT_STATUS_AWAITING_USER_REVIEW_CG, # Added for CG logic
    AGENT_TYPE_ADMIN, AGENT_TYPE_PM, AGENT_TYPE_WORKER,
    ADMIN_STATE_STARTUP, ADMIN_STATE_CONVERSATION, ADMIN_STATE_PLANNING, ADMIN_STATE_WORK_DELEGATED, ADMIN_STATE_WORK, ADMIN_STATE_STANDBY,
    PM_STATE_STARTUP, PM_STATE_MANAGE, PM_STATE_WORK, PM_STATE_AUDIT, PM_STATE_STANDBY,
    # Add new PM states for checks
    PM_STATE_ACTIVATE_WORKERS, PM_STATE_BUILD_TEAM_TASKS, PM_STATE_REPORT_CHECK,
    WORKER_STATE_WAIT, WORKER_STATE_WORK, WORKER_STATE_TEST, WORKER_STATE_REPORT, WORKER_STATE_DECOMPOSE
)

if TYPE_CHECKING:
    from src.agents.core import Agent
    from src.agents.manager import AgentManager
    from src.agents.cycle_components.cycle_context import CycleContext

from src.agents.tool_activity import is_unhandled_project_request, last_user_text  # Round 1r
from src.agents.assignable_work import ASSIGNMENT_CHECK_TAG, assignment_hint_for  # Round 2p
from src.agents.tool_guidance import (  # Round 3v
    offered_in, request_state_text, state_change_note, summary_state, tools_line)


def forced_report_details(agent) -> str:
    """
    Round 2p: what a worker forced into worker_report after 3 failed cycles needs to know. 2026-10-21 18:08:45: W1's two
    complete src/server.py versions were rejected for a syntax error; in worker_report it sent the write twice more (refused:
    file_system is not allowed there) and only went back to work 7 minutes later.
    """
    from src.agents.tool_activity import is_tool_result_failure
    last_error = ""
    for msg in reversed(list(getattr(agent, "message_history", None) or [])):
        if isinstance(msg, dict) and msg.get("role") == "tool" and is_tool_result_failure(msg.get("name"), msg.get("content")):
            last_error = " ".join(str(msg.get("content") or "").split())[:400]
            break
    task_id = getattr(agent, "active_task_id", None) or getattr(agent, "current_task_id", None)
    back = (f"call the 'request_state' tool with state='worker_work' and task_id='{task_id}'" if task_id
            else "call the 'request_state' tool with state='worker_work' and your task_id")
    details = f" In this state you can NOT change files: send your report with send_message, then {back} to continue the fix."
    if last_error:
        details += f" Your last error was: {last_error}"
    return details

logger = logging.getLogger(__name__)

def failed_cycle_excuse(agent: Any) -> Optional[str]:
    """
    Round 2y: why a worker cycle without a successful tool call is NOT a failed cycle (None if it is one). Three failed
    cycles in a row force the worker to report. 2026-10-22 14:53:33 W1 was forced to report after three rejected
    complete writes of src/game.js whose error moved from line 102 to 117 to 134; a reply that was cut off or whose tool
    call was dropped (Round 2x: retried, not counted by the Guardian) counted as failed too.
    * the reply was unusable but tried to act (core.excused_unusable_reply), or
    * a rejected text of a new file got its error further down (rejected_drafts.take_progress).
    """
    try:
        from src.tools import rejected_drafts
        progressed = rejected_drafts.take_progress(getattr(agent, 'agent_id', ''))
    except Exception:
        progressed = False
    try:
        from src.agents.core import excused_unusable_reply
        if excused_unusable_reply(agent):
            return "its reply was cut off, lost or hit the full context window (it is retried)"
    except Exception:
        pass
    if progressed:
        return "its rejected new file now fails further down (the repair is progressing)"
    if cycle_ran_a_command(agent):
        return "a command it ran ended with an exit code (e.g. failing tests): a result, not a failed call"
    return None


_STATE_REFUSAL_RE = re.compile(r"cannot be used in the '([\w-]+)' state, so NOTHING was done")


def refused_in_other_state(result_content: Any, current_state: Optional[str]) -> bool:
    """
    Round 4l: True for a tool result that is the state refusal (tool_activity.state_tool_block_message) of a state OTHER than
    the agent's current one. Such calls are no repeats in the current state: 2026-10-31 02:37:22, 02:38:24 and 02:42:25 W3
    was moved back to worker_report 10-35 s after it returned to worker_work, because its replace_lines call counted as
    the 3rd/4th repeat together with the copies worker_report had refused.
    """
    match = _STATE_REFUSAL_RE.search(str(result_content or "")[:600])
    return bool(match) and match.group(1) != str(current_state or "")


LOOP_COOLDOWN_WAIT_MAX = 60.0  # Round 4l: the longest wait for a loop override blocked by the LoopCoordinator cooldown


def loop_cooldown_wait(coordinator: Any, agent_id: str, intervention_type: str) -> float:
    """Round 4l: seconds to wait before the blocked intervention may run (0..LOOP_COOLDOWN_WAIT_MAX). Never raises."""
    try:
        return max(0.0, min(float(coordinator.remaining_cooldown(agent_id, intervention_type)), LOOP_COOLDOWN_WAIT_MAX))
    except Exception:
        return 0.0


def cycle_ran_a_command(agent: Any) -> bool:
    """
    Round 4k: True if a tool result of the agent's last reply (the tool messages after its last assistant message) is a
    command that RAN and reported its exit code (tool_activity.command_ran). Round 3w stopped counting such results as PM tool
    failures; workers still counted them: 2026-10-30 22:36:07 W1 was forced to worker_report after (1) a read of the test file
    it was about to write, (2) a write the framework refused and (3) its first pytest run, which ran and reported exit code 4.
    """
    from src.agents.tool_activity import command_ran
    for msg in reversed(list(getattr(agent, "message_history", None) or [])):
        if not isinstance(msg, dict):
            continue
        if msg.get("role") == "assistant":
            break
        if msg.get("role") == "tool" and command_ran(msg.get("name"), msg.get("content")):
            return True
    return False


class NextStepScheduler:
    """
    Determines and schedules the next step for an agent after a processing cycle.
    Handles retries, failovers, and reactivation logic.
    """

    def __init__(self, manager: 'AgentManager'):
        self._manager = manager

    async def schedule_next_step(self, context: 'CycleContext') -> None:
        """
        Schedules the next step for the agent based on the outcome of the current cycle.
        This includes retrying, triggering failover, or reactivating for a new turn.
        """
        agent = context.agent
        agent_id = agent.agent_id

        # Append tool results to history if they exist in the context (Round 4k: unless the cycle handler already did,
        # before a state change requested together with the tool calls)
        if context.all_tool_results and not getattr(context, 'tool_results_in_history', False):
            for tool_result in context.all_tool_results:
                agent.message_history.append(tool_result)
            logger.info(f"NextStepScheduler: Appended {len(context.all_tool_results)} tool result(s) to agent '{agent_id}' history.")

        # Round 1p: the planning-retry budget only applies while Admin stays in the planning state.
        if getattr(agent, '_planning_retry_count', 0) and agent.state != ADMIN_STATE_PLANNING:
            agent._planning_retry_count = 0

        # --- Diagnostic: Log context at start of schedule_next_step ---
        logger.debug(f"NextStepScheduler (START): Agent '{getattr(agent, 'agent_id', 'N/A')}', "
                     f"History Len: {len(agent.message_history) if agent and hasattr(agent, 'message_history') and agent.message_history is not None else 'N/A'}")


        if getattr(context, 'last_error_obj', None) is None and getattr(agent, '_failover_exhaustion_retry_count', 0):
            # Round 3u: the provider answered again - the next outage starts with the short cooldown again
            agent._failover_exhaustion_retry_count = 0
        if getattr(context, 'last_error_obj', None) is None and not getattr(context, 'trigger_failover', False):
            # Round 4h: a provider the user was told is down answers again - tell them
            from src.agents.provider_outage import note_provider_answered
            await note_provider_answered(self._manager, agent)

        if getattr(context, 'last_error_obj', None) is None and not context.trigger_failover \
                and isinstance(getattr(agent, '_configured_model', None), dict):
            # Round 3z: some time after a failover switch, back to the model the agent was configured with
            from src.agents.failover_handler import FAILOVER_RETURN_AFTER_SECONDS, return_to_configured_model
            await return_to_configured_model(self._manager, agent, "a cycle without errors after the failover",
                                             min_age=FAILOVER_RETURN_AFTER_SECONDS)

        if context.trigger_failover:
            logger.warning(f"NextStepScheduler: Agent '{agent_id}' ({context.current_model_key_for_tracking}) requires failover. Error: {context.last_error_content[:100]}")
            failover_successful = await self._manager.handle_agent_model_failover(agent_id, context.last_error_obj or Exception("Unknown error triggering failover"))
            if failover_successful:
                logger.info(f"NextStepScheduler: Failover successful for agent '{agent_id}'. Agent config updated. Re-scheduling cycle.")
                setattr(agent, '_failover_exhaustion_retry_count', 0)  # Reset on success
                await self._schedule_new_cycle(agent, 0) # Reset retry count for new config
            else:
                # --- INFINITE DELAYED AUTO-RETRY on failover exhaustion ---
                retry_count = getattr(agent, '_failover_exhaustion_retry_count', 0)
                retry_count += 1
                setattr(agent, '_failover_exhaustion_retry_count', retry_count)
                
                # Infinite retries with exponential backoff capped at 300 seconds (5 mins)
                base_cooldown = 15
                cooldown_seconds = min(300, base_cooldown * (2 ** (retry_count - 1)))
                
                logger.warning(
                    f"NextStepScheduler: Failover exhausted for agent '{agent_id}'. "
                    f"Scheduling auto-retry {retry_count} after {cooldown_seconds}s cooldown."
                )
                await self._manager.send_to_ui({
                    "type": "status", "agent_id": agent_id,
                    "content": f"All providers down. Auto-retry {retry_count} in {cooldown_seconds}s..."
                })
                # Round 4h: a server that stays down is told to the USER in the main chat (once per outage)
                from src.agents.provider_outage import note_provider_outage
                await note_provider_outage(self._manager, agent, getattr(context, 'last_error_content', ''))
                
                # Reset the failover state so it can try all providers again
                if hasattr(agent, '_failover_state'):
                    del agent._failover_state
                if hasattr(agent, '_failed_models_this_cycle'):
                    agent._failed_models_this_cycle.clear()
                
                # Wait cooldown then retry
                await asyncio.sleep(cooldown_seconds)
                
                # Restore agent to IDLE and reschedule
                agent.set_status(AGENT_STATUS_IDLE)
                await self._schedule_new_cycle(agent, 0)
            self._log_end_of_schedule_next_step(agent, "Path A - Failover Triggered")
            return

        if context.needs_reactivation_after_cycle:
            reactivation_reason = self._determine_reactivation_reason(context)
            logger.info(f"NextStepScheduler: Reactivating agent '{agent_id}' ({context.current_model_key_for_tracking}) due to: {reactivation_reason}.")
            if agent.status != AGENT_STATUS_ERROR:
                agent.set_status(AGENT_STATUS_IDLE)

            # Check if the reactivation is for Admin AI after project creation workflow
            # and the last message in its history is the specific framework notification.
            if agent.agent_type == AGENT_TYPE_ADMIN and \
               agent.state == ADMIN_STATE_CONVERSATION and \
               reactivation_reason == "agent action taken": # This is the reason set when workflow adds notification
                last_message = agent.message_history[-1] if agent.message_history else None
                if last_message and \
                   last_message.get("role") == "system_framework_notification" and \
                   "has been created and is now awaiting user approval" in last_message.get("content", ""):
                    logger.info(f"NextStepScheduler: Suppressing immediate reactivation of Admin AI '{agent_id}' after project creation notification. Admin AI should wait for user input.")
                    # Do not schedule a new cycle, let the user interact or another event trigger the Admin AI.
                    self._log_end_of_schedule_next_step(agent, "Path B - Suppressed Reactivation for Admin AI post-project creation")
                    return

            # FIXED: Don't immediately reactivate Admin AI after work state transition
            # Let it process naturally in the next cycle
            if agent.agent_type == AGENT_TYPE_ADMIN and context.state_change_requested_this_cycle and agent.state == ADMIN_STATE_WORK:
                logger.info(f"NextStepScheduler: Admin AI '{agent_id}' transitioned to work state - will process naturally")
                # Don't force immediate reactivation - this was causing the infinite loop

            await self._schedule_new_cycle(agent, 0)
            self._log_end_of_schedule_next_step(agent, "Path B - Needs Reactivation")
            return

        if context.is_retryable_error_type and context.retry_count < context.max_retries_for_cycle:
            next_retry_count = context.retry_count + 1
            logger.warning(f"NextStepScheduler: Transient error for '{agent_id}' on {context.current_model_key_for_tracking}. Retrying in {context.retry_delay_for_cycle:.1f}s ({next_retry_count}/{context.max_retries_for_cycle}). Last Error: {context.last_error_content[:100]}")
            await self._manager.send_to_ui({"type": "status", "agent_id": agent_id, "content": f"Provider issue... Retrying '{agent.model}' (Attempt {next_retry_count + 1})..."})
            await asyncio.sleep(context.retry_delay_for_cycle)
            if agent.status != AGENT_STATUS_ERROR:
                agent.set_status(AGENT_STATUS_IDLE)
            await self._schedule_new_cycle(agent, next_retry_count)
            self._log_end_of_schedule_next_step(agent, "Path C - Retry Scheduled")
            return

        if context.is_retryable_error_type and context.retry_count >= context.max_retries_for_cycle:
            logger.error(f"NextStepScheduler: Agent '{agent_id}' ({context.current_model_key_for_tracking}) reached max retries ({context.max_retries_for_cycle}) for retryable errors. Triggering failover.")
            failover_successful = await self._manager.handle_agent_model_failover(agent_id, context.last_error_obj or ValueError("Max retries reached"))
            if failover_successful:
                logger.info(f"NextStepScheduler: Failover successful for agent '{agent_id}' after max retries. Re-scheduling cycle.")
                await self._schedule_new_cycle(agent, 0)
            else:
                logger.error(f"NextStepScheduler: Failover handler exhausted options for agent '{agent_id}' after max retries. Agent remains in ERROR state.")
            self._log_end_of_schedule_next_step(agent, "Path D - Max Retries -> Failover")
            return
        
        if context.cycle_completed_successfully:
            # --- Start Persistent Agent Logic ---
            # These states represent continuous work loops. Agents in these states should
            # be reactivated by default unless they explicitly change state.
            persistent_states = {
                (AGENT_TYPE_PM, PM_STATE_MANAGE),
                (AGENT_TYPE_PM, PM_STATE_AUDIT),
                (AGENT_TYPE_WORKER, WORKER_STATE_WORK),
                (AGENT_TYPE_WORKER, WORKER_STATE_TEST),
                (AGENT_TYPE_WORKER, WORKER_STATE_REPORT),
                (AGENT_TYPE_ADMIN, ADMIN_STATE_WORK),
            }
            
            # Admin planning state: reactivate ONLY after tool execution so the LLM can
            # process the result and produce a plan.  Do NOT add to persistent_states
            # (that would cause infinite generation loops).
            if (agent.agent_type, agent.state) == (AGENT_TYPE_ADMIN, ADMIN_STATE_PLANNING):
                if context.executed_tool_successfully_this_cycle:
                    logger.info(f"NextStepScheduler: Admin AI '{agent_id}' executed tool in planning state - reactivating to process result and produce plan.")
                    agent.set_status(AGENT_STATUS_IDLE)
                    await self._schedule_new_cycle(agent, 0)
                    self._log_end_of_schedule_next_step(agent, "Path B-Planning-ToolReactivation")
                    return
                else:
                    # Round 1p: if the planning cycle produced no plan (no workflow trigger matched), ask again with explicit
                    # feedback instead of idling forever. Bounded; a reply that asks the user a question is left alone.
                    from src.agents.tool_activity import (
                        MAX_PLANNING_RETRIES, PLANNING_RETRY_MESSAGE, last_assistant_text, planning_reply_needs_retry,
                    )
                    planning_retries = getattr(agent, '_planning_retry_count', 0)
                    if (not context.plan_submitted_this_cycle) and planning_reply_needs_retry(last_assistant_text(agent.message_history)):
                        if planning_retries < MAX_PLANNING_RETRIES:
                            agent._planning_retry_count = planning_retries + 1
                            logger.warning(f"NextStepScheduler: Admin AI '{agent_id}' finished planning without a plan. Re-requesting it ({agent._planning_retry_count}/{MAX_PLANNING_RETRIES}).")
                            agent.message_history.append({"role": "system", "content": PLANNING_RETRY_MESSAGE})
                            await self._manager.send_to_ui({
                                "type": "status", "agent_id": agent_id,
                                "content": f"Admin AI did not write the plan; asking again ({agent._planning_retry_count}/{MAX_PLANNING_RETRIES})..."
                            })
                            agent.set_status(AGENT_STATUS_IDLE)
                            await self._schedule_new_cycle(agent, 0)
                            self._log_end_of_schedule_next_step(agent, "Path B-Planning-RetryNoPlan")
                            return
                        logger.error(f"NextStepScheduler: Admin AI '{agent_id}' still produced no plan after {MAX_PLANNING_RETRIES} retries. Giving up and idling.")
                        await self._manager.send_to_ui({
                            "type": "system_event", "agent_id": agent_id,
                            "content": "[Framework] Admin AI could not produce a project plan. Please send your request again or rephrase it."
                        })
                    logger.info(f"NextStepScheduler: Admin AI '{agent_id}' finished planning cycle without tool use - allowing natural idle (plan output expected).")
            # Round 1r: the user asked for a project but Admin answered with chat text and no state change (seen in 'startup').
            # Switch to planning ourselves, once per request, instead of leaving the user without a plan.
            elif (agent.agent_type == AGENT_TYPE_ADMIN
                  and agent.state in (ADMIN_STATE_STARTUP, ADMIN_STATE_CONVERSATION, ADMIN_STATE_STANDBY)
                  and not context.state_change_requested_this_cycle
                  and not context.executed_tool_successfully_this_cycle
                  and is_unhandled_project_request(agent)):
                agent._auto_planning_for = last_user_text(agent.message_history)
                workflow_manager = getattr(self._manager, 'workflow_manager', None)
                # Round 3l: never the same user request twice
                from src.agents.replanning_guard import replanning_block_message, note_planning_started
                replan_block = replanning_block_message(self._manager, agent)
                switched = bool(not replan_block and workflow_manager
                                and workflow_manager.change_state(agent, ADMIN_STATE_PLANNING))
                if switched:
                    note_planning_started(agent)
                if switched:
                    logger.warning(f"NextStepScheduler: Admin AI '{agent_id}' answered a project request with chat text only. Framework switched it to planning.")
                    agent.message_history.append({
                        "role": "user",
                        "content": f"[System State Change]: State changed to {ADMIN_STATE_PLANNING}. Your instructions have been updated. Please proceed."
                    })
                    await self._manager.send_to_ui({
                        "type": "status", "agent_id": agent_id,
                        "content": "Project request detected - Admin AI is now planning the project..."
                    })
                    agent.set_status(AGENT_STATUS_IDLE)
                    await self._schedule_new_cycle(agent, 0)
                    self._log_end_of_schedule_next_step(agent, "Path B-Admin-AutoPlanning")
                    return
                logger.error(f"NextStepScheduler: Admin AI '{agent_id}' got a project request but the switch to planning failed. Idling.")
            # BALANCED FIX: Admin AI work state logic - reactivate after tool execution to process results
            # IMPORTANT: Only applies to ADMIN_STATE_WORK - other states (startup, conversation) should NOT loop
            elif (agent.agent_type, agent.state) == (AGENT_TYPE_ADMIN, ADMIN_STATE_WORK):
                if context.executed_tool_successfully_this_cycle:
                    logger.info(f"NextStepScheduler: Admin AI '{agent_id}' executed tools successfully - reactivating to process results")
                    agent.set_status(AGENT_STATUS_IDLE)
                    await self._schedule_new_cycle(agent, 0)
                else:
                    # Only check for continuation if no tools were executed
                    should_continue_work = await self._should_admin_continue_work(agent, context)
                    if should_continue_work:
                        logger.info(f"NextStepScheduler: Admin AI '{agent_id}' continuing work state - no tools executed")
                        agent.set_status(AGENT_STATUS_IDLE)
                        await self._schedule_new_cycle(agent, 0)
                    else:
                        logger.info(f"NextStepScheduler: Admin AI '{agent_id}' work appears complete")
                        # Round 5d: 2026-11-11 14:48:45 the Admin AI gave its final answer in 'work' and this branch only
                        # logged that: the agent stayed in 'work' with the status 'processing' - the UI showed "Admin AI
                        # processing" for good while the model server was idle. Its work is done: it is idle again and
                        # back in the conversation, where the user's next message is answered.
                        try:
                            workflow_manager = getattr(self._manager, 'workflow_manager', None)
                            if workflow_manager is not None and workflow_manager.change_state(agent, ADMIN_STATE_CONVERSATION):
                                logger.info(f"NextStepScheduler: Admin AI '{agent_id}' finished its work without requesting a "
                                            f"state; moved back to '{ADMIN_STATE_CONVERSATION}'.")
                        except Exception as back_err:
                            logger.warning(f"NextStepScheduler: could not move Admin AI '{agent_id}' back to the conversation: {back_err}")
                        agent.set_status(AGENT_STATUS_IDLE)
            # This logic ensures that if an agent in a persistent state completes a cycle
            # without error and without requesting a state change, it gets reactivated.
            elif (agent.agent_type, agent.state) in persistent_states and not context.state_change_requested_this_cycle:
                # Track consecutive failed cycles            # 1. Worker needs explicit state transition attribute
                if agent.agent_type == AGENT_TYPE_WORKER and agent.state in [WORKER_STATE_WORK, WORKER_STATE_TEST]:
                    if not context.executed_tool_successfully_this_cycle and context.action_taken_this_cycle:
                        excused = failed_cycle_excuse(agent)  # Round 2y
                        if excused:
                            logger.info(f"NextStepScheduler: Worker '{agent_id}' cycle had no successful tool call, but {excused} - "
                                        f"not counted as a failed cycle ({getattr(agent, '_consecutive_failed_cycles', 0)} so far).")
                        else:
                            current_failures = getattr(agent, '_consecutive_failed_cycles', 0)
                            setattr(agent, '_consecutive_failed_cycles', current_failures + 1)
                    elif context.executed_tool_successfully_this_cycle:
                        setattr(agent, '_consecutive_failed_cycles', 0)
                        
                    if getattr(agent, '_consecutive_failed_cycles', 0) >= 3:
                        # Round 5f: answered in the work state first (src/agents/loop_answer.py)
                        from src.agents.loop_answer import answer_loop_in_place
                        loop_reply = answer_loop_in_place(agent, "failed_cycles")
                        if loop_reply:
                            setattr(agent, '_consecutive_failed_cycles', 0)
                            agent.message_history.append({"role": "system", "content": loop_reply})
                            agent.set_status(AGENT_STATUS_IDLE)
                            await self._schedule_new_cycle(agent, 0)
                            self._log_end_of_schedule_next_step(agent, "Path B-Worker-Failure-AnsweredInPlace")
                            return
                        logger.critical(f"NextStepScheduler: Worker '{agent_id}' had {getattr(agent, '_consecutive_failed_cycles')} consecutive failed cycles. FORCING transition to report state.")
                        if hasattr(self._manager, 'workflow_manager'):
                            if hasattr(self._manager, 'loop_coordinator') and not self._manager.loop_coordinator.should_intervene(agent_id, "emergency_override"):
                                logger.warning(f"NextStepScheduler: Emergency override for '{agent_id}' blocked by LoopCoordinator.")
                                setattr(agent, '_consecutive_failed_cycles', 0)
                                agent.set_status(AGENT_STATUS_IDLE)
                                await self._schedule_new_cycle(agent, 0)
                                return
                            if hasattr(self._manager, 'loop_coordinator'):
                                self._manager.loop_coordinator.record_intervention(agent_id, "emergency_override")
                                
                            self._manager.workflow_manager.change_state(agent, WORKER_STATE_REPORT)
                            setattr(agent, '_consecutive_failed_cycles', 0)
                            override_msg = "[EMERGENCY SYSTEM OVERRIDE]: You have failed to execute tools successfully for 3 consecutive cycles. The framework has automatically transitioned you to the 'worker_report' state. You MUST now summarize the issues you encountered and report back to the PM."
                            override_msg += forced_report_details(agent)  # Round 2p: the last error and the way back to work
                            agent.message_history.append({"role": "system", "content": override_msg})
                            await self._note_forced_report(agent)  # Round 3d: the PM hears of repeated forced reports
                            if self._manager and hasattr(self._manager, 'db_manager') and self._manager.current_session_db_id:
                                asyncio.create_task(self._manager.db_manager.log_interaction(session_id=self._manager.current_session_db_id, agent_id=agent.agent_id, role="system_emergency_override", content=override_msg))
                            agent.set_status(AGENT_STATUS_IDLE)
                            await self._schedule_new_cycle(agent, 0)
                            self._log_end_of_schedule_next_step(agent, "Path B-Worker-Failure-Override")
                            return

                # Add loop detection for all persistent states to prevent infinite stagnation
                # Workers in work/test states get a higher threshold since multi-file edits
                # naturally involve re-reading the same files between edits
                dup_threshold = 4 if (agent.agent_type == AGENT_TYPE_WORKER and agent.state in [WORKER_STATE_WORK, WORKER_STATE_TEST]) else 2
                is_stuck_in_loop = getattr(agent, '_duplicate_tool_call_count', 0) >= dup_threshold
                if not is_stuck_in_loop and self._detect_tool_execution_loops(agent):
                    is_stuck_in_loop = True
                    
                if is_stuck_in_loop:
                    logger.critical(f"NextStepScheduler: Agent '{agent_id}' is stuck in a loop in persistent state '{agent.state}'. FORCING intervention.")
                    if hasattr(self._manager, 'loop_coordinator') and not self._manager.loop_coordinator.should_intervene(agent_id, "stuck_loop_nudge"):
                        # Round 4l: not a new cycle of the SAME context at once. 2026-10-31 02:35:16-02:35:52 W3 (moved to
                        # worker_report 10 s earlier) sent the same refused replace_lines call 9 times in 36 s: each loop
                        # override was blocked by this cooldown and the cycle was started again immediately, unchanged. The
                        # repeats also stayed in its history. The rest of the cooldown is waited out (no model call), then
                        # the override is made.
                        state_before = agent.state
                        wait = loop_cooldown_wait(self._manager.loop_coordinator, agent_id, "stuck_loop_nudge")
                        logger.warning(f"NextStepScheduler: Loop override for '{agent_id}' blocked by LoopCoordinator cooldown; "
                                       f"waiting {wait:.0f}s (no new cycle of the same context) before the override.")
                        if wait > 0:
                            await asyncio.sleep(wait)
                        if agent.state != state_before:
                            logger.info(f"NextStepScheduler: '{agent_id}' changed from '{state_before}' to '{agent.state}' "
                                        "while the loop override waited; leaving it to that change.")
                            self._log_end_of_schedule_next_step(agent, "Path B-Persistent-Loop-StateChangedWhileWaiting")
                            return
                        if not self._manager.loop_coordinator.should_intervene(agent_id, "stuck_loop_nudge"):
                            setattr(agent, '_duplicate_tool_call_count', 0)
                            agent.set_status(AGENT_STATUS_IDLE)
                            await self._schedule_new_cycle(agent, 0)
                            return
                    if hasattr(self._manager, 'loop_coordinator'):
                        self._manager.loop_coordinator.record_intervention(agent_id, "stuck_loop_nudge")
                        
                    # Round 5f: a worker at work is answered where it works (src/agents/loop_answer.py)
                    from src.agents.loop_answer import answer_loop_in_place
                    loop_reply = answer_loop_in_place(agent, "repeat")
                    if loop_reply:
                        setattr(agent, '_duplicate_tool_call_count', 0)
                        if len(agent.message_history) > 6:
                            agent.message_history = agent.message_history[:-4]  # the repeats themselves, as below
                        agent.message_history.append({"role": "system", "content": loop_reply})
                        agent.set_status(AGENT_STATUS_IDLE)
                        await self._schedule_new_cycle(agent, 0)
                        self._log_end_of_schedule_next_step(agent, "Path B-Persistent-Loop-AnsweredInPlace")
                        return
                    if agent.agent_type == AGENT_TYPE_WORKER and agent.state in [WORKER_STATE_WORK, WORKER_STATE_TEST, WORKER_STATE_REPORT]:
                        if hasattr(self._manager, 'workflow_manager'):
                            try:
                                target_state = WORKER_STATE_REPORT if agent.state in [WORKER_STATE_WORK, WORKER_STATE_TEST] else WORKER_STATE_WAIT
                                self._manager.workflow_manager.change_state(agent, target_state)
                                setattr(agent, '_duplicate_tool_call_count', 0)
                                
                                # CRITICAL FIX: Truncate message history to break context loop for workers
                                history_len = len(agent.message_history)
                                if history_len > 6:
                                    # Pop the last 4 messages to remove the repetitive loop context
                                    agent.message_history = agent.message_history[:-4]
                                    logger.info(f"NextStepScheduler: Truncated last 4 messages from Worker '{agent_id}' to break loop context.")
                                
                                override_msg = f"[EMERGENCY SYSTEM OVERRIDE]: You were stuck in an infinite loop repeating the exact same tool calls. The framework has automatically transitioned you to the '{target_state}' state. You MUST stop repeating your previous actions."
                                agent.message_history.append({"role": "system", "content": override_msg})
                                if target_state == WORKER_STATE_REPORT:
                                    await self._note_forced_report(agent)  # Round 3d
                                if self._manager and hasattr(self._manager, 'db_manager') and self._manager.current_session_db_id:
                                    await self._manager.db_manager.log_interaction(session_id=self._manager.current_session_db_id, agent_id=agent.agent_id, role="system_emergency_override", content=override_msg)
                                agent.set_status(AGENT_STATUS_IDLE)
                                await self._schedule_new_cycle(agent, 0)
                                self._log_end_of_schedule_next_step(agent, "Path B-Persistent-Loop-Override")
                                return
                            except Exception as e:
                                logger.error(f"NextStepScheduler: Failed to force state change for looping worker: {e}")
                    elif agent.agent_type == AGENT_TYPE_PM and agent.state in [PM_STATE_MANAGE, PM_STATE_WORK, PM_STATE_AUDIT]:
                        if hasattr(self._manager, 'workflow_manager'):
                            try:
                                # For PM, force a context refresh by clearing immediate history and asking for a summary
                                setattr(agent, '_duplicate_tool_call_count', 0)
                                
                                # CRITICAL FIX: Truncate message history to break context loop
                                history_len = len(agent.message_history)
                                if history_len > 6:
                                    # Pop the last 4 messages to remove the repetitive loop context
                                    agent.message_history = agent.message_history[:-4]
                                    logger.info(f"NextStepScheduler: Truncated last 4 messages from PM '{agent_id}' to break loop context.")

                                override_msg = "[EMERGENCY SYSTEM OVERRIDE]: You are stuck in an infinite loop repeating the same actions. You MUST STOP. Take a step back, review the overall project status via 'project_management' list_tasks, and decide on a NEW course of action. Do NOT repeat your previous tool calls."
                                agent.message_history.append({"role": "system", "content": override_msg})
                                if self._manager and hasattr(self._manager, 'db_manager') and self._manager.current_session_db_id:
                                    await self._manager.db_manager.log_interaction(session_id=self._manager.current_session_db_id, agent_id=agent.agent_id, role="system_emergency_override", content=override_msg)
                            except Exception as e:
                                logger.error(f"NextStepScheduler: Failed to apply intervention for looping PM: {e}")

                # Round 2e: a PM that only keeps looking at the task/agent lists goes to standby instead of polling the shared model.
                # Round 2f: ... but only while work is still OPEN. On 2026-10-19 10:28 every task was finished, the Round 2e rule
                # put PM1 in standby, and the project was never audited or reported (2.5 idle hours until the run was stopped).
                if agent.agent_type == AGENT_TYPE_PM and agent.state == PM_STATE_MANAGE:
                    from src.agents.tool_activity import (
                        PM_MANAGE_MAX_IDLE_TURNS, PM_IDLE_STANDBY_MESSAGE, PM_ALL_DONE_AUDIT_MESSAGE, PM_LIST_ALL_TASKS_MESSAGE,
                        pm_listing_status, trailing_monitoring_turns,
                    )
                    idle_turns = trailing_monitoring_turns(agent.message_history)
                    if idle_turns >= PM_MANAGE_MAX_IDLE_TURNS and hasattr(self._manager, 'workflow_manager'):
                        listing_status = pm_listing_status(agent.message_history, agent_id)
                        target_state, message = None, None
                        # Round 2p: not to standby while a ready task waits for an idle worker (2026-10-21 18:20-18:31: PM1 was
                        # parked 4 times although Kick-off Task 3 was ready and W2 idle; it was assigned 10 minutes late). The
                        # PM is told the exact call once per pm_manage visit; after that the old rule applies.
                        assignment_hint = None
                        if listing_status == "open" and idle_turns < 2 * PM_MANAGE_MAX_IDLE_TURNS and not any(
                                isinstance(m, dict) and ASSIGNMENT_CHECK_TAG in str(m.get("content", "")) for m in agent.message_history):
                            assignment_hint = assignment_hint_for(self._manager, agent)
                        if assignment_hint:
                            agent.message_history.append({"role": "system", "content": assignment_hint})
                            logger.warning(f"NextStepScheduler: PM '{agent_id}' made {idle_turns} monitoring-only turns, but a ready "
                                           "task waits for an idle worker: NOT moved to standby; told which call assigns it.")
                        elif listing_status == "open" or idle_turns >= 2 * PM_MANAGE_MAX_IDLE_TURNS:
                            target_state, message = PM_STATE_STANDBY, PM_IDLE_STANDBY_MESSAGE.format(turns=idle_turns)
                        elif listing_status == "done":
                            target_state, message = PM_STATE_AUDIT, PM_ALL_DONE_AUDIT_MESSAGE
                        elif not any(isinstance(m, dict) and str(m.get("content", "")).startswith(PM_LIST_ALL_TASKS_MESSAGE.split("{turns}")[0])
                                     for m in agent.message_history):  # once per pm_manage visit (history is cleared on entry)
                            agent.message_history.append({"role": "system",
                                                          "content": PM_LIST_ALL_TASKS_MESSAGE.format(turns=idle_turns)})
                        if target_state and self._manager.workflow_manager.change_state(agent, target_state):
                            logger.warning(f"NextStepScheduler: PM '{agent_id}' made {idle_turns} monitoring-only turns in a row in "
                                           f"'{PM_STATE_MANAGE}' (task list: {listing_status}). Moved it to '{target_state}'.")
                            agent.message_history.append({"role": "system", "content": message})
                            agent.set_status(AGENT_STATUS_IDLE)
                            if target_state == PM_STATE_AUDIT:
                                from src.utils.program_run_check import audit_run_note  # Round 4d
                                run_note = await audit_run_note(self._manager)
                                if run_note:
                                    agent.message_history.append({"role": "system", "content": run_note})
                                await self._schedule_new_cycle(agent, 0)
                                self._log_end_of_schedule_next_step(agent, "Path B-PM-Idle-AllDone-Audit")
                            else:
                                self._log_end_of_schedule_next_step(agent, "Path B-PM-Idle-Standby")
                            return

                logger.info(f"NextStepScheduler: Agent '{agent_id}' is in a persistent state ('{agent.state}'). Reactivating for continuous work.")

                # ENFORCEMENT: PM_AUDIT state cycle limits
                if getattr(agent, 'agent_type', '') == AGENT_TYPE_PM and getattr(agent, 'state', '') == PM_STATE_AUDIT:
                    current_count = getattr(agent, '_pm_audit_cycle_count', 0)
                    setattr(agent, '_pm_audit_cycle_count', current_count + 1)
                    
                    if getattr(agent, '_pm_audit_cycle_count') > 30:
                        if hasattr(self._manager, 'workflow_manager'):
                            logger.critical(f"NextStepScheduler: PM '{agent_id}' has been in 'pm_audit' for {getattr(agent, '_pm_audit_cycle_count')} cycles. Forcing transition to pm_standby to prevent infinite loop.")
                            self._manager.workflow_manager.change_state(agent, PM_STATE_STANDBY)
                            setattr(agent, '_pm_audit_cycle_count', 0)
                            
                            override_msg = "[System Enforcement]: You failed to complete the audit within the maximum allowed steps. The system has automatically transitioned you to standby state to prevent compute waste."
                            agent.message_history.append({"role": "system", "content": override_msg})
                            
                            agent.set_status(AGENT_STATUS_IDLE)
                            await self._schedule_new_cycle(agent, 0)
                            self._log_end_of_schedule_next_step(agent, "Path B-PMAudit-Limit-Override")
                            return
                
                agent.set_status(AGENT_STATUS_IDLE)
                await self._schedule_new_cycle(agent, 0)
            # ROOT CAUSE FIX: Removed aggressive reactivation logic that was causing infinite loops
            # Admin AI should process tool results naturally without forced immediate reactivation
            # --- End Persistent Agent Logic ---
            elif agent.agent_type == AGENT_TYPE_PM and \
                 agent.state == PM_STATE_STARTUP:
                logger.warning(f"NextStepScheduler: PM agent '{agent_id}' in PM_STARTUP finished the cycle but failed to transition out. Reactivating to enforce startup workflow.")
                if hasattr(agent, '_failed_models_this_cycle'): agent._failed_models_this_cycle.clear()
                agent.set_status(AGENT_STATUS_IDLE)
                await self._schedule_new_cycle(agent, 0)
            elif agent.agent_type == AGENT_TYPE_PM and \
                 agent.state in [PM_STATE_BUILD_TEAM_TASKS, PM_STATE_ACTIVATE_WORKERS]:
                logger.info(f"NextStepScheduler: PM agent '{agent_id}' in state '{agent.state}' completed cycle. Reactivating to enforce transitional workflow.")
                if hasattr(agent, '_failed_models_this_cycle'): agent._failed_models_this_cycle.clear()
                if agent.status != AGENT_STATUS_ERROR:
                    if not (agent.status == AGENT_STATUS_AWAITING_USER_REVIEW_CG and getattr(agent, 'cg_awaiting_user_decision', False)):
                        agent.set_status(AGENT_STATUS_IDLE)
                        await self._schedule_new_cycle(agent, 0)
            # FIX: worker_decompose is a transitional state requiring multiple
            # add_task calls.  Without reactivation the worker goes idle after
            # its first tool call and never wakes up.
            elif agent.agent_type == AGENT_TYPE_WORKER and \
                 agent.state == WORKER_STATE_DECOMPOSE and not context.state_change_requested_this_cycle:
                # Round 1k: a prose-only reply (no tool call at all, no state change) cannot make progress in this
                # state. Tell the worker what to do instead of re-activating it with an unchanged history.
                # Capped at 2 nudges in a row; any tool call resets the counter.
                if context.executed_tool_successfully_this_cycle or context.action_taken_this_cycle:
                    setattr(agent, '_decompose_prose_nudges', 0)
                    # Round 1x: a worker that writes files in worker_decompose has decided not to decompose: move it to
                    # worker_work (its real prompt and token budget) exactly as if it had requested the state itself.
                    if await self._promote_decompose_worker_that_writes(agent):
                        self._log_end_of_schedule_next_step(agent, "Path Worker-Decompose-PromotedToWork")
                        return
                else:
                    prose_nudges = getattr(agent, '_decompose_prose_nudges', 0)
                    if prose_nudges < 2:
                        setattr(agent, '_decompose_prose_nudges', prose_nudges + 1)
                        agent.message_history.append({
                            "role": "system",
                            "content": (
                                "[Framework Notice]: You replied with text only, but in worker_decompose you must act with a tool call. "
                                "Either call project_management with action 'add_task' to create each sub-task, or, if the task needs "
                                f"no decomposition, call request_state with state='{WORKER_STATE_WORK}'. Do not reply with prose only."
                            ),
                        })
                        logger.warning(f"NextStepScheduler: Worker '{agent_id}' replied with prose only in worker_decompose. Added nudge {prose_nudges + 1}/2.")
                logger.info(f"NextStepScheduler: Worker '{agent_id}' in worker_decompose state completed cycle. Reactivating for continued decomposition.")
                if agent.status != AGENT_STATUS_ERROR:
                    agent.set_status(AGENT_STATUS_IDLE)
                    await self._schedule_new_cycle(agent, 0)
            elif agent.agent_type == AGENT_TYPE_PM and \
                 agent.state == PM_STATE_REPORT_CHECK and not context.state_change_requested_this_cycle:
                
                # ENFORCEMENT: pm_report_check cycle cap (DYNAMIC based on team size)
                # With N workers, each report may take 2-3 cycles (read + respond + update).
                # Use max(8, num_workers * 3) to scale appropriately.
                num_workers = 0
                try:
                    team_id = self._manager.state_manager.get_agent_team(agent_id)
                    if team_id:
                        team_members = self._manager.state_manager.get_agents_in_team(team_id)
                        num_workers = sum(1 for m in team_members if getattr(m, 'agent_type', '') == AGENT_TYPE_WORKER)
                except Exception:
                    num_workers = 0
                dynamic_cap = max(8, num_workers * 3)
                
                current_count = getattr(agent, '_pm_report_check_cycle_count', 0)
                setattr(agent, '_pm_report_check_cycle_count', current_count + 1)
                
                if getattr(agent, '_pm_report_check_cycle_count') > dynamic_cap:
                    logger.critical(f"NextStepScheduler: PM '{agent_id}' has been in 'pm_report_check' for {getattr(agent, '_pm_report_check_cycle_count')} cycles (cap={dynamic_cap}, workers={num_workers}). Forcing transition to pm_manage to prevent infinite loop.")
                    if hasattr(self._manager, 'workflow_manager'):
                        self._manager.workflow_manager.change_state(agent, PM_STATE_MANAGE)
                        setattr(agent, '_pm_report_check_cycle_count', 0)
                        
                        override_msg = (
                            f"[System Enforcement]: You have completed reviewing worker reports. "
                            f"The system has automatically transitioned you to 'pm_manage'. "
                            f"Now review PROJECT_PLAN.md and autonomously create/assign the next phase of tasks."
                        )
                        agent.message_history.append({"role": "system", "content": override_msg})
                        
                        agent.set_status(AGENT_STATUS_IDLE)
                        await self._schedule_new_cycle(agent, 0)
                        self._log_end_of_schedule_next_step(agent, "Path B-PMReportCheck-Limit-Override")
                        return

                if getattr(context, 'action_taken_this_cycle', False):
                    # PM executed a tool (e.g., send_message, project_management). Allow it to stay in this state to read the result.
                    logger.info(f"NextStepScheduler: PM agent '{agent_id}' in pm_report_check executed a tool. Reactivating to process result.")
                    if hasattr(agent, '_failed_models_this_cycle'): agent._failed_models_this_cycle.clear()
                    if agent.status != AGENT_STATUS_ERROR:
                        agent.set_status(AGENT_STATUS_IDLE)
                        await self._schedule_new_cycle(agent, 0)
                else:
                    logger.warning(f"NextStepScheduler: PM agent '{agent_id}' in pm_report_check forgot to request state change. Auto-reverting to pm_manage.")
                    if hasattr(agent, '_failed_models_this_cycle'): agent._failed_models_this_cycle.clear()
                    if agent.status != AGENT_STATUS_ERROR:
                        if not (agent.status == AGENT_STATUS_AWAITING_USER_REVIEW_CG and getattr(agent, 'cg_awaiting_user_decision', False)):
                            self._manager.workflow_manager.change_state(agent, PM_STATE_MANAGE)
                            agent.set_status(AGENT_STATUS_IDLE)
                            # Let the periodic timer wake it up to prevent busy-looping
            # Round 5i: + admin_standby. 2026-11-17 20:06:22 the user wrote "I've tried http://0.0.0.0:8080 but there is
            # nothing there"; admin_ai (in admin_standby) read server/server.py - and its turn ended there: the user got no
            # answer. A turn whose only tool calls showed a message to the user (and acknowledged messages) IS the reply.
            # Round 6a: also after a tool call that FAILED - its result is for the Admin AI to read and act on. 2026-12-02
            # 09:51:06 the user asked "Can you please start it for me and give me the URL?"; admin_ai's start command
            # failed ("cd: can't cd to /shared_workspace") and its turn ended there: no answer, the user gave up.
            # Round 6d: + startup - the Admin AI answers the user's FIRST message in 'startup'. 2026-12-02 12:46:19 (Round 6c
            # kept the Guardian from resetting it to admin_standby) its welcome came with a tool call and the turn ended
            # there ("no specific reactivation needed"): the user saw no word, and a first request with a tool call would
            # have ended the same way.
            elif agent.agent_type == AGENT_TYPE_ADMIN and agent.state in (ADMIN_STATE_STARTUP, ADMIN_STATE_CONVERSATION,
                                                                          ADMIN_STATE_STANDBY):
                from src.agents.tool_activity import only_user_reply
                tool_results = getattr(context, 'all_tool_results', None)
                if (context.executed_tool_successfully_this_cycle or bool(tool_results)) \
                        and not context.state_change_requested_this_cycle and not only_user_reply(tool_results):
                    logger.info(f"NextStepScheduler: Admin AI '{agent_id}' executed a tool in state '{agent.state}'. Reactivating to process result.")
                    agent.set_status(AGENT_STATUS_IDLE)
                    await self._schedule_new_cycle(agent, 0)
                    self._log_end_of_schedule_next_step(agent, "Path B-Admin-Conversation-ToolReactivation")
                    return
                else:
                    logger.info(f"NextStepScheduler: Admin AI '{agent_id}' finished conversation turn cleanly without pending tool results.")
                    # Round 6b: a turn that leaves the user's message unanswered gets one more turn; after a second silent
                    # turn the user is told (src/agents/user_answer.py). 2026-12-02 10:22:56 admin_ai went to standby
                    # after 54 tool calls without a word to the user, and again after the user's "?".
                    if agent.status != AGENT_STATUS_ERROR and agent.status != AGENT_STATUS_AWAITING_USER_REVIEW_CG:
                        from src.agents.user_answer import after_silent_turn
                        if await after_silent_turn(self._manager, agent) == "nudged":
                            agent.set_status(AGENT_STATUS_IDLE)
                            await self._schedule_new_cycle(agent, 0)
                            self._log_end_of_schedule_next_step(agent, "Path B-Admin-UnansweredUser")
                            return
                    if agent.status != AGENT_STATUS_ERROR:
                        # Round 2b: keep a pending CG concern (2026-10-18 17:39 this reset made it unresolvable)
                        if not (agent.status == AGENT_STATUS_AWAITING_USER_REVIEW_CG and getattr(agent, 'cg_awaiting_user_decision', False)):
                            agent.set_status(AGENT_STATUS_IDLE)
            else:
                logger.info(f"NextStepScheduler: Agent '{agent_id}' ({context.current_model_key_for_tracking}) finished cycle cleanly, no specific reactivation needed by this scheduler.")
                if hasattr(agent, '_failed_models_this_cycle'): agent._failed_models_this_cycle.clear()
                if agent.status != AGENT_STATUS_ERROR:
                    # Only set to IDLE if not awaiting user decision on a CG concern
                    if not (agent.status == AGENT_STATUS_AWAITING_USER_REVIEW_CG and getattr(agent, 'cg_awaiting_user_decision', False)):
                        agent.set_status(AGENT_STATUS_IDLE)
        else:
            # This block handles cases where cycle_completed_successfully is False,
            # but it's not a retryable error and not triggering failover.
            # E.g. an internal workflow error that doesn't fit other categories.
            if not context.trigger_failover and not context.is_retryable_error_type:
                logger.warning(f"NextStepScheduler: Agent '{agent_id}' cycle ended without explicit success or trigger. Status: {agent.status}. Last Error: {context.last_error_content[:100]}. Setting Idle if not Error and not awaiting CG review.")
                if agent.status != AGENT_STATUS_ERROR:
                    # Only set to IDLE if not awaiting user decision on a CG concern
                    if not (agent.status == AGENT_STATUS_AWAITING_USER_REVIEW_CG and getattr(agent, 'cg_awaiting_user_decision', False)):
                        agent.set_status(AGENT_STATUS_IDLE)

                # CRITICAL FIX: PM agents in transitional states MUST be rescheduled even
                # when the cycle did not complete successfully (e.g. malformed LLM output,
                # failed tool call).  Previously PMs in build_team_tasks or
                # activate_workers would silently stop here — this was the root cause of
                # the "PM breakdown before workers start" bug.
                if agent.agent_type == AGENT_TYPE_PM and \
                   agent.state in [PM_STATE_BUILD_TEAM_TASKS, PM_STATE_ACTIVATE_WORKERS]:
                    logger.warning(f"NextStepScheduler: PM agent '{agent_id}' in transitional state '{agent.state}' had a FAILED cycle. Rescheduling to recover.")
                    if agent.status != AGENT_STATUS_ERROR:
                        agent.set_status(AGENT_STATUS_IDLE)
                        await self._schedule_new_cycle(agent, 0)
                        self._log_end_of_schedule_next_step(agent, "Path E-PM-Recovery")
                        return
        
        self._log_end_of_schedule_next_step(agent, "Path E - Default End")

    async def _note_forced_report(self, agent: 'Agent') -> None:
        """
        Round 3d: counts a forced worker_report on the worker's current task. Round 5x: as a time the task was stuck, on
        the ladder of src/agents/task_escalation.py - at its counts the Guardian tells the PM, then the Admin AI, then the
        user, with the last error. Never raises.
        """
        try:
            from src.agents.task_escalation import escalate, record_forced_report
            from src.agents.tool_activity import is_tool_result_failure
            due = record_forced_report(agent)
            if not due:
                return
            task_id, count, rung = due
            last_error = ""
            for msg in reversed(list(getattr(agent, "message_history", None) or [])):
                if isinstance(msg, dict) and msg.get("role") == "tool" and is_tool_result_failure(msg.get("name"), msg.get("content")):
                    last_error = " ".join(str(msg.get("content") or "").split())[:300]
                    break
            await escalate(self._manager, agent, task_id, count, rung, last_error)
        except Exception as err:
            logger.error(f"NextStepScheduler: escalation of the forced reports of '{getattr(agent, 'agent_id', '?')}' failed: {err}")

    def _log_end_of_schedule_next_step(self, agent: 'Agent', path_identifier: str) -> None:
        logger.debug(f"NextStepScheduler (END via {path_identifier}): Agent '{getattr(agent, 'agent_id', 'N/A')}', "
                     f"History Len: {len(agent.message_history) if agent and hasattr(agent, 'message_history') and agent.message_history is not None else 'N/A'}")

    def _determine_reactivation_reason(self, context: 'CycleContext') -> str:
        if context.state_change_requested_this_cycle:
            return f"state change to '{context.agent.state}'"
        if context.plan_submitted_this_cycle:
            return "Admin plan submission"
        if context.executed_tool_successfully_this_cycle:
            return "successful tool execution"
        if context.thought_produced_this_cycle and context.agent.agent_type == AGENT_TYPE_PM and context.agent.state == PM_STATE_STARTUP:
             return "PM startup thought produced (considered progress)"
        if context.action_taken_this_cycle: 
            return "agent action taken"
        return "unspecified condition (needs_reactivation_after_cycle was true)"

    async def _should_admin_continue_work(self, agent: 'Agent', context: 'CycleContext') -> bool:
        """
        Determine if Admin AI should continue in work state or transition out.
        
        ENHANCED: More intelligent continuation logic that prevents loops while allowing legitimate work.
        """
        # CRITICAL: Always honor explicit state change requests
        if context.state_change_requested_this_cycle:
            logger.info(f"NextStepScheduler: Admin AI '{agent.agent_id}' requested state change - stopping work continuation")
            return False
        
        # CRITICAL: If system error without any action, stop to prevent error loops
        if context.last_error_obj and not context.action_taken_this_cycle:
            logger.info(f"NextStepScheduler: Admin AI '{agent.agent_id}' had system error without action - stopping work continuation")
            return False
        
        # ENHANCED: More sophisticated tool execution analysis
        if context.executed_tool_successfully_this_cycle:
            # Check for dangerous tool repetition patterns
            tool_loop_detected = self._detect_tool_execution_loops(agent)
            if tool_loop_detected:
                logger.warning(f"NextStepScheduler: Admin AI '{agent.agent_id}' showing tool execution loop pattern - stopping continuation")
                return False
            
            # Check if this appears to be completion-oriented tool usage
            completion_indicators = self._check_for_completion_signals(agent, context)
            if completion_indicators:
                logger.info(f"NextStepScheduler: Admin AI '{agent.agent_id}' showing completion signals - allowing natural transition")
                return False
            
            logger.info(f"NextStepScheduler: Admin AI '{agent.agent_id}' successfully executed tools - allowing continuation")
            # Reset problematic counters on successful tool execution
            if hasattr(agent, '_consecutive_empty_work_cycles'):
                agent._consecutive_empty_work_cycles = 0
            
            return True
        
        # CRITICAL FIX: Enhanced detection for tool_information + list_tools infinite loop
        if hasattr(agent, 'message_history') and len(agent.message_history) >= 4:
            # Look specifically for tool_information + list_tools patterns
            recent_tool_info_calls = []
            for msg in reversed(agent.message_history[-8:]):  # Check last 8 messages
                if msg.get('role') == 'assistant' and msg.get('tool_calls'):
                    for call in msg.get('tool_calls', []):
                        if (call.get('name') == 'tool_information' and 
                            call.get('arguments', {}).get('action') == 'list_tools'):
                            recent_tool_info_calls.append({
                                'call': call,
                                'timestamp': time.time()  # Approximate timestamp
                            })
                    
                    if len(recent_tool_info_calls) >= 2:  # We have enough to check for loops
                        break
            
            # CRITICAL: Detect tool_information + list_tools loop (the specific pattern from logs)
            if len(recent_tool_info_calls) >= 2:
                logger.error(f"NextStepScheduler: Admin AI '{agent.agent_id}' detected tool_information+list_tools INFINITE LOOP - applying critical intervention")
                
                # Check if we've already provided tool_information loop guidance recently
                recent_interventions = []
                for msg in agent.message_history[-5:]:
                    if (msg.get('role') == 'system' and 
                        'tool_information' in msg.get('content', '').lower() and
                        'loop' in msg.get('content', '').lower()):
                        recent_interventions.append(msg)
                
                if len(recent_interventions) >= 1:
                    # We've already intervened for this pattern - force completion
                    logger.critical(f"NextStepScheduler: Admin AI '{agent.agent_id}' ignoring tool_information loop intervention - forcing task completion")
                    
                    # Round 3v: the state is changed below - the note names it (it asked for state='conversation' and
                    # claimed "Tool testing has been completed", a task the Admin AI never had)
                    completion_message = (
                        "[EMERGENCY SYSTEM OVERRIDE]: You have ignored the previous intervention about the tool_information loop.\n"
                        + state_change_note(AGENT_TYPE_ADMIN, ADMIN_STATE_CONVERSATION)
                    )
                    
                    agent.message_history.append({"role": "system", "content": completion_message})
                    
                    # Log the emergency override
                    if self._manager and hasattr(self._manager, 'db_manager') and self._manager.current_session_db_id:
                        try:
                            await self._manager.db_manager.log_interaction(
                                session_id=self._manager.current_session_db_id,
                                agent_id=agent.agent_id,
                                role="system_emergency_override",
                                content=completion_message
                            )
                        except Exception as db_err:
                            logger.error(f"NextStepScheduler: Failed to log emergency override to DB: {db_err}")
                    
                    # Force state change if the agent still doesn't comply
                    if hasattr(self._manager, 'workflow_manager'):
                        try:
                            self._manager.workflow_manager.change_state(agent, ADMIN_STATE_CONVERSATION)
                            logger.critical(f"NextStepScheduler: FORCED state change to conversation for agent '{agent.agent_id}'")
                            return False  # Don't continue work state
                        except Exception as state_change_err:
                            logger.error(f"NextStepScheduler: Failed to force state change: {state_change_err}")
                    
                    return True  # Give one final chance
                else:
                    # First intervention for tool_information loop
                    # Round 3v: the tools OFFERED in this state, no JSON example, the Admin AI's own state
                    tools_now = tools_line(agent.agent_type, agent.state, offered_in(self._manager, agent.agent_type, agent.state, agent=agent))
                    loop_breaking_message = (
                        "[CRITICAL Framework Intervention]: You are stuck in a tool_information + list_tools infinite loop. "
                        "You repeatedly call `tool_information` with action='list_tools'.\n\n"
                        "MANDATORY INSTRUCTIONS TO BREAK THE LOOP:\n"
                        "1. STOP calling tool_information with list_tools - you already have the tool list\n"
                        f"2. {tools_now or 'Your tools are named in [TOOL USE] of your system prompt.'}\n"
                        "3. Call ONE other tool (NOT tool_information) for the next step of your task\n"
                        f"4. When your task is done, write a short summary and call {request_state_text(summary_state(agent.agent_type))}\n\n"
                        "CRITICAL: Your next response MUST NOT contain tool_information calls. Use a different tool or request state change."
                    )
                    
                    agent.message_history.append({"role": "system", "content": loop_breaking_message})
                    logger.critical(f"NextStepScheduler: Applied tool_information loop intervention for agent '{agent.agent_id}'")
                    
                    # Log this critical intervention
                    if self._manager and hasattr(self._manager, 'db_manager') and self._manager.current_session_db_id:
                        try:
                            await self._manager.db_manager.log_interaction(
                                session_id=self._manager.current_session_db_id,
                                agent_id=agent.agent_id,
                                role="system_critical_intervention",
                                content=loop_breaking_message
                            )
                        except Exception as db_err:
                            logger.error(f"NextStepScheduler: Failed to log critical intervention to DB: {db_err}")
                    
                    # Reset counters
                    if hasattr(agent, '_consecutive_empty_work_cycles'):
                        agent._consecutive_empty_work_cycles = 0
                    if hasattr(agent, '_work_cycle_count'):
                        agent._work_cycle_count = 0
                    
                    return True  # Give one chance with the intervention
            
            # ENHANCED: General tool execution loop detection (for other patterns)
            all_recent_tool_executions = []
            for msg in reversed(agent.message_history[-10:]):
                if msg.get('role') == 'assistant' and msg.get('tool_calls'):
                    tool_calls = msg.get('tool_calls', [])
                    if tool_calls:
                        tool_signature = []
                        for call in tool_calls:
                            tool_signature.append(f"{call.get('name', '')}:{call.get('arguments', {})}")
                        all_recent_tool_executions.append('|'.join(tool_signature))
                    
                    if len(all_recent_tool_executions) >= 3:
                        break
            
            if len(all_recent_tool_executions) >= 3:
                last_execution = all_recent_tool_executions[0]
                if last_execution and 'tool_information' not in last_execution:  # Skip if we already handled tool_information above
                    identical_count = sum(1 for exec in all_recent_tool_executions if exec == last_execution)
                    if identical_count >= 3:
                        logger.error(f"NextStepScheduler: Admin AI '{agent.agent_id}' detected general tool execution loop - forcing intervention")
                        
                        # General loop intervention (less aggressive than tool_information specific)
                        general_loop_message = (
                            "[Framework Intervention]: You are repeating the same tool execution pattern multiple times. "
                            f"Detected pattern: {last_execution}\n\n"
                            "Please try a different approach or tool to continue your work, or provide a summary "
                            f"if your task is complete and call {request_state_text(summary_state(agent.agent_type))}"
                        )
                        
                        agent.message_history.append({"role": "system", "content": general_loop_message})
                        return True
        
        # Check for explicit completion indicators in the agent's recent responses
        if hasattr(agent, 'message_history') and agent.message_history:
            # Look for completion messages in the last assistant response
            recent_messages = agent.message_history[-2:] if len(agent.message_history) >= 2 else agent.message_history
            for msg in reversed(recent_messages):
                if msg.get('role') == 'assistant':
                    # Ensure content is a string before calling .lower()
                    content = msg.get('content') or ''
                    content_lower = content.lower()
                    completion_phrases = [
                        'task completed', 'work finished', 'testing complete', 
                        'all tools tested', 'work done', 'task finished',
                        'completed successfully', 'finished testing',
                        'work is complete', 'task is complete'
                    ]
                    if any(phrase in content_lower for phrase in completion_phrases):
                        logger.info(f"NextStepScheduler: Admin AI '{agent.agent_id}' indicated work completion - stopping continuation")
                        return False
        
        # Check for problematic empty response patterns that indicate the AI is stuck
        if not context.action_taken_this_cycle and not context.thought_produced_this_cycle:
            # Track consecutive empty cycles
            if not hasattr(agent, '_consecutive_empty_work_cycles'):
                agent._consecutive_empty_work_cycles = 0
            agent._consecutive_empty_work_cycles += 1
            
            logger.warning(f"NextStepScheduler: Admin AI '{agent.agent_id}' had empty cycle #{agent._consecutive_empty_work_cycles} in work state")
            
            # After 2 consecutive empty cycles, inject progressive guidance
            if agent._consecutive_empty_work_cycles >= 2:
                logger.error(f"NextStepScheduler: Admin AI '{agent.agent_id}' had {agent._consecutive_empty_work_cycles} consecutive empty cycles. Injecting progressive guidance.")

                # Round 3v: no "copy this response" templates with a JSON tool call written as text (the Admin AI calls
                # tools natively) and no state='conversation' (its state is 'admin_conversation').
                done_call = request_state_text(summary_state(agent.agent_type))
                if agent._consecutive_empty_work_cycles <= 2:
                    guidance_message = (
                        "[CRITICAL Framework Intervention]: You have been producing empty responses. Your next reply must DO "
                        "something: call one of your tools for the next step of your task (a native tool call, never written "
                        f"as text), or write a short summary of your results and call {done_call}."
                    )
                elif agent._consecutive_empty_work_cycles <= 4:
                    guidance_message = (
                        "[EMERGENCY Framework Intervention]: You are STILL producing empty responses. Write a short summary "
                        f"of what you have found so far for the user and call {done_call}."
                    )
                else:
                    # Final escalation: force the state change and tell the agent (the message used to be added only when
                    # the state change failed - the agent was moved without a word)
                    guidance_message = (
                        "[FINAL SYSTEM OVERRIDE]: You have failed to respond appropriately after multiple interventions.\n"
                        + state_change_note(AGENT_TYPE_ADMIN, ADMIN_STATE_CONVERSATION)
                    )
                    if hasattr(self._manager, 'workflow_manager'):
                        try:
                            logger.critical(f"NextStepScheduler: FORCING state change for Admin AI '{agent.agent_id}' due to persistent empty responses")
                            changed = self._manager.workflow_manager.change_state(agent, ADMIN_STATE_CONVERSATION)
                            if changed is not False:
                                agent.message_history.append({"role": "system", "content": guidance_message})
                            agent._consecutive_empty_work_cycles = 0
                            return False  # Don't continue work state
                        except Exception as state_change_err:
                            logger.error(f"NextStepScheduler: Failed to force state change: {state_change_err}")
                    # the state was not changed: no note that says it was
                    guidance_message = ("[FINAL SYSTEM OVERRIDE]: You have failed to respond appropriately after multiple "
                                        f"interventions. Write a short summary of your findings for the user and call {done_call}.")

                agent.message_history.append({"role": "system", "content": guidance_message})

                # Log this intervention to the database for traceability
                if self._manager and hasattr(self._manager, 'db_manager') and self._manager.current_session_db_id:
                    try:
                        await self._manager.db_manager.log_interaction(
                            session_id=self._manager.current_session_db_id,
                            agent_id=agent.agent_id,
                            role="system_intervention",
                            content=guidance_message
                        )
                    except Exception as db_err:
                        logger.error(f"NextStepScheduler: Failed to log intervention to DB: {db_err}")

                # After too many empty cycles, force a state transition
                if agent._consecutive_empty_work_cycles >= 5:
                    logger.critical(f"NextStepScheduler: Admin AI '{agent.agent_id}' failed to respond to interventions. Forcing state transition.")
                    # Force transition to conversation state
                    if hasattr(self._manager, 'workflow_manager'):
                        try:
                            self._manager.workflow_manager.change_state(agent, 'admin_conversation')
                            agent._consecutive_empty_work_cycles = 0
                            return False
                        except Exception as state_change_err:
                            logger.error(f"NextStepScheduler: Failed to force state change: {state_change_err}")

                # Reset counter for next attempt
                if agent._consecutive_empty_work_cycles <= 3:
                    agent._consecutive_empty_work_cycles = 0  # Reset for gentle guidance
                
                # Return True to allow the agent to be re-scheduled with the new guidance
                return True
        else:
            # Reset empty cycle counter when meaningful action is taken
            if hasattr(agent, '_consecutive_empty_work_cycles'):
                agent._consecutive_empty_work_cycles = 0
        
        # ENHANCED: Check for completion signals even when no action was taken
        # This handles cases where the agent has completed its task but hasn't explicitly requested a state change
        if self._check_for_completion_signals(agent, context):
            logger.info(f"NextStepScheduler: Admin AI '{agent.agent_id}' showing completion signals - allowing natural transition")
            return False
        
        # Failsafe: Check if Admin AI has been in work state for too long
        work_cycle_limit = 12  # Reduced from 15 to prevent excessive loops
        if not hasattr(agent, '_work_cycle_count'):
            agent._work_cycle_count = 0
            
        agent._work_cycle_count += 1
        
        if agent._work_cycle_count >= work_cycle_limit:
            logger.warning(f"NextStepScheduler: Admin AI '{agent.agent_id}' has been in work state for {work_cycle_limit} cycles - forcing completion")
            # Reset counter and inject completion guidance
            agent._work_cycle_count = 0
            completion_msg = {
                "role": "system", 
                "content": "[Framework Notice: Work session limit reached. Please summarize your work and transition to conversation state if appropriate.]"
            }
            agent.message_history.append(completion_msg)
            return False
            
        # DEFAULT: Continue working - Admin AI should stay active in work state for multi-step workflows
        # This allows it to process tool results, make decisions, and continue with next steps
        logger.info(f"NextStepScheduler: Admin AI '{agent.agent_id}' continuing work state (cycle {agent._work_cycle_count}) - multi-step workflow in progress")
        return True

    def _detect_tool_execution_loops(self, agent: 'Agent') -> bool:
        """
        Detect if the agent is executing the same tools repeatedly in a loop pattern.
        
        Smart detection: Workers doing genuine multi-file work use diverse tools
        (read file A, edit file B, search, write file C). This is NOT a loop even
        if they call the same tool name multiple times with different arguments.
        
        A real loop is: identical (tool_name + args) repeated 3+ times, OR
        a tight A-B-A-B alternation with identical signatures.
        
        Returns True if a dangerous loop pattern is detected.
        """
        if not hasattr(agent, 'message_history') or len(agent.message_history) < 6:
            return False
        
        # Round 3m: which calls changed a file (a successful write/edit), to tell "edit, run the tests again" from a loop
        from src.agents.tool_activity import is_tool_result_failure, _written_path
        results_by_id = {}
        for msg in agent.message_history[-24:]:
            if isinstance(msg, dict) and msg.get('role') == 'tool' and msg.get('tool_call_id') is not None:
                results_by_id[msg['tool_call_id']] = (msg.get('name'), msg.get('content'))

        # Look at recent tool executions — collect signatures
        recent_tool_calls = []
        for msg in reversed(agent.message_history[-12:]):  # Check last 12 messages for wider window
            if msg.get('role') == 'assistant' and msg.get('tool_calls'):
                for call in msg.get('tool_calls', []):
                    tool_name = call.get('name', '')
                    tool_args = call.get('arguments', {})
                    # Full signature = name + args (exact match)
                    full_signature = f"{tool_name}:{tool_args}"
                    result = results_by_id.get(call.get('id')) if isinstance(call, dict) else None
                    if result is not None and refused_in_other_state(result[1], getattr(agent, 'state', None)):
                        continue  # Round 4l: refused by the state the agent was in then - no repeat in this state

                    changed_file = bool(isinstance(call, dict) and _written_path(call) and result is not None
                                        and not is_tool_result_failure(result[0] or tool_name, result[1]))
                    # Name-only signature (for diversity check)
                    recent_tool_calls.append({
                        'full': full_signature,
                        'name': tool_name,
                        'args': str(tool_args),
                        'changed_file': changed_file,
                    })
                if len(recent_tool_calls) >= 6:  # Enough to analyze
                    break

        if len(recent_tool_calls) < 4:
            return False

        # === Check 1: Identical full signatures repeated 3+ times ===
        # Round 3m: ... with no file changed in between. 2026-10-24 22:57:09 W1 ran `node tests/game.test.js` for the third
        # time - after a successful edit before each run - and was forced to report: "edit, test again" is how a worker fixes
        # a failing test, not a loop (the same call 3 times with nothing changed still is).
        last_full = recent_tool_calls[0]['full']
        identical_count = sum(1 for call in recent_tool_calls[:6] if call['full'] == last_full)
        unchanged_repeats = 0  # the same call, newest first, until another call changed a file
        for call in recent_tool_calls[:6]:
            if call['full'] == last_full:
                unchanged_repeats += 1
            elif call['changed_file']:
                break
        if unchanged_repeats >= 3:
            logger.warning(f"NextStepScheduler: Detected tool execution loop - identical call repeated {identical_count} times: '{recent_tool_calls[0]['name']}'")
            return True
        if identical_count >= 3:
            logger.info(f"NextStepScheduler: '{agent.agent_id}' repeated '{recent_tool_calls[0]['name']}' {identical_count} "
                        "times, but files were changed in between (edit, then run again) - not a loop.")
        
        # === Check 2: Alternating A-B-A-B pattern (with identical args) ===
        if len(recent_tool_calls) >= 4:
            if (recent_tool_calls[0]['full'] == recent_tool_calls[2]['full'] and 
                recent_tool_calls[1]['full'] == recent_tool_calls[3]['full'] and
                recent_tool_calls[0]['full'] != recent_tool_calls[1]['full']):
                logger.warning(f"NextStepScheduler: Detected alternating tool execution pattern")
                return True
        
        # === Check 3: Progress check — are tool ARGUMENTS actually changing? ===
        # If the agent is calling the same tool name but with DIFFERENT arguments
        # (e.g., reading different files), that's productive work, not a loop.
        unique_full_sigs = set(call['full'] for call in recent_tool_calls[:6])
        if len(unique_full_sigs) >= 3:
            # 3+ unique tool call signatures in recent history = making progress
            logger.debug(f"NextStepScheduler: Agent has {len(unique_full_sigs)} unique tool signatures - productive work, not a loop")
            return False
        
        return False
    
    def _check_for_completion_signals(self, agent: 'Agent', context: 'CycleContext') -> bool:
        """
        Check if the agent's recent behavior suggests task completion.
        
        Returns True if completion signals are detected.
        """
        if not hasattr(agent, 'message_history') or not agent.message_history:
            return False
        
        # Check recent assistant messages for completion indicators
        for msg in reversed(agent.message_history[-3:]):
            if msg.get('role') == 'assistant':
                content = msg.get('content', '').lower()
                completion_phrases = [
                    'task completed', 'work finished', 'testing complete',
                    'all tools tested', 'work done', 'task finished',
                    'completed successfully', 'finished testing',
                    'work is complete', 'task is complete',
                    'summary of my work', 'final results',
                    'analysis complete', 'investigation complete'
                ]
                
                if any(phrase in content for phrase in completion_phrases):
                    logger.info(f"NextStepScheduler: Detected completion signal in agent response: '{content[:100]}...'")
                    return True
        
        # Check if the agent has been working with diminishing returns
        # (fewer tool calls in recent cycles)
        recent_tool_counts = []
        for msg in reversed(agent.message_history[-6:]):
            if msg.get('role') == 'assistant':
                tool_count = len(msg.get('tool_calls', []))
                recent_tool_counts.append(tool_count)
                if len(recent_tool_counts) >= 3:
                    break
        
        # If we have 3+ cycles with decreasing tool usage, might be winding down
        if len(recent_tool_counts) >= 3:
            # Check for declining pattern
            if (recent_tool_counts[0] < recent_tool_counts[1] and 
                recent_tool_counts[1] <= recent_tool_counts[2] and
                recent_tool_counts[0] == 0):  # Latest cycle has no tools
                logger.info(f"NextStepScheduler: Detected declining tool usage pattern suggesting completion")
                return True
        
        return False

    async def _promote_decompose_worker_that_writes(self, agent) -> bool:
        """
        Round 1x: if the worker's last tool calls wrote files while it is in worker_decompose, move it to worker_work
        (same task bookkeeping as a request_state call) and reschedule. Returns True when the worker was moved.
        """
        try:
            from src.agents.tool_activity import files_written_in_last_turn
            written = files_written_in_last_turn(agent.message_history)
            if not written:
                return False
            task_id = getattr(agent, 'current_task_id', None) or getattr(agent, 'active_task_id', None)
            cycle_handler = getattr(self._manager, 'cycle_handler', None)
            if cycle_handler is not None and hasattr(cycle_handler, '_handle_worker_task_tracking'):
                cycle_handler._handle_worker_task_tracking(agent, WORKER_STATE_WORK, task_id)
            if not self._manager.workflow_manager.change_state(agent, WORKER_STATE_WORK):
                return False
        except ValueError as blocked:
            logger.info(f"NextStepScheduler: Worker '{agent.agent_id}' wrote files in worker_decompose but cannot move to worker_work: {blocked}")
            return False
        except Exception as e:
            logger.warning(f"NextStepScheduler: Could not promote worker '{agent.agent_id}' from worker_decompose: {e}")
            return False
        files = ", ".join(written[:5])
        agent.message_history.append({
            "role": "system",
            "content": (
                f"[Framework Notice]: You already started the task (you wrote: {files}), so it needs no decomposition. "
                f"You are now in '{WORKER_STATE_WORK}'. Read the file(s) again if you need them, finish the task, run the "
                "tests, then request 'worker_report'."
            ),
        })
        logger.warning(f"NextStepScheduler: Worker '{agent.agent_id}' wrote {written[:5]} in worker_decompose. Moved it to '{WORKER_STATE_WORK}'.")
        agent.set_status(AGENT_STATUS_IDLE)
        await self._schedule_new_cycle(agent, 0)
        return True

    async def _schedule_new_cycle(self, agent: 'Agent', retry_count: int) -> None:
        """Schedules a new cycle for the agent using the AgentManager."""
        logger.debug(f"NextStepScheduler (_schedule_new_cycle): Agent '{getattr(agent, 'agent_id', 'N/A')}', "
                     f"History Len: {len(agent.message_history) if agent and hasattr(agent, 'message_history') and agent.message_history is not None else 'N/A'}")

        logger.info(f"NextStepScheduler._schedule_new_cycle: CRITICAL - Scheduling new cycle for agent ID '{agent.agent_id}', instance ID: {id(agent)}, retry: {retry_count}")
        try:
            # AgentManager.schedule_cycle is now async, so await it.
            # It returns the task object, or None if scheduling failed internally.
            task = await self._manager.schedule_cycle(agent, retry_count)
            if task:
                 logger.info(f"NextStepScheduler: Successfully created asyncio task {getattr(task, 'get_name', lambda: 'N/A')()} for next cycle of '{agent.agent_id}'.")
            else:
                 escalation = getattr(self._manager, 'cg_escalation', None)
                 reason = escalation.cycle_block_reason(agent) if escalation is not None and hasattr(escalation, 'cycle_block_reason') else None
                 if isinstance(reason, str) and reason:
                     # Round 2o: deliberately not started (Constitutional Guardian hold / system pause); it starts afterwards
                     logger.info(f"NextStepScheduler: next cycle of '{agent.agent_id}' waits: {reason}.")
                 else:
                     logger.error(f"NextStepScheduler: Manager.schedule_cycle did not return a task for agent '{agent.agent_id}'. Next cycle might not run.")
        except Exception as schedule_err:
            logger.error(f"NextStepScheduler: FAILED to create/schedule asyncio task for next cycle of '{agent.agent_id}': {schedule_err}", exc_info=True)
