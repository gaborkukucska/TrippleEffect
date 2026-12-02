# START OF FILE src/agents/interaction_handler.py
import asyncio
import json
import logging
from typing import TYPE_CHECKING, Dict, Any, Optional, List, Tuple
import copy # Import copy for deepcopy
import re # Import re for matching agent IDs
import time # Import time for failed_tool_result timestamp

# Import base types and tools
from src.llm_providers.base import ToolResultDict, MessageDict  # type: ignore[import]
from src.tools.manage_team import ManageTeamTool  # type: ignore[import]
from src.tools.send_message import SendMessageTool  # type: ignore[import]
from src.tools.project_management import ProjectManagementTool  # type: ignore[import]
from src.tools.tool_parser import parse_tool_call  # type: ignore[import]

# Import status constants and agent types
from src.agents.constants import (  # type: ignore[import]
    AGENT_STATUS_IDLE, AGENT_STATUS_PROCESSING, AGENT_STATUS_EXECUTING_TOOL,
    AGENT_TYPE_WORKER, AGENT_TYPE_PM, WORKER_STATE_WORK, BOOTSTRAP_AGENT_ID, AGENT_STATUS_ERROR,
    AGENT_STATUS_AWAITING_CG_REVIEW, AGENT_STATUS_AWAITING_USER_REVIEW_CG, # Added CG states
    PM_STATE_REPORT_CHECK, PM_STATE_STARTUP, PM_STATE_BUILD_TEAM_TASKS,
    PM_STATE_ACTIVATE_WORKERS, PM_STATE_WORK, WORKER_STATE_WAIT,
    CONSTITUTIONAL_GUARDIAN_AGENT_ID,  # Round 2o
    AGENT_TYPE_ADMIN,  # Round 5i
)

# Import helper for prompt update
from src.agents.prompt_utils import update_agent_prompt_team_id  # type: ignore[import]

# Type hinting for AgentManager and Agent
if TYPE_CHECKING:
    from src.agents.manager import AgentManager  # type: ignore[import]
    from src.agents.core import Agent  # type: ignore[import]
    from src.agents.workflow_manager import AgentWorkflowManager  # type: ignore[import]

logger = logging.getLogger(__name__)

_NEW_REQUEST_RE = re.compile(r"\bnew (?:request|project|requirements?|feature request)\b", re.IGNORECASE)


def admin_new_request_refusal(sender: Any, target: Any, content: Any) -> Optional[str]:
    """Round 4b: the refusal for the Admin AI's message that gives a PM a NEW request (admin_conversation), or None."""
    try:
        from src.agents.constants import AGENT_TYPE_ADMIN, ADMIN_STATE_CONVERSATION
        if getattr(sender, "agent_type", None) != AGENT_TYPE_ADMIN or getattr(target, "agent_type", None) != AGENT_TYPE_PM:
            return None
        if getattr(sender, "state", None) != ADMIN_STATE_CONVERSATION or not _NEW_REQUEST_RE.search(str(content or "")):
            return None
        return ("[Manager Feedback for SendMessage]: NOTHING was delivered: a new or changed request does not reach a PM by "
                "message - its approved plan and tasks would not change. If the USER asked for something new or for a change, "
                "request state 'planning' (the plan becomes an UPDATE of the project). If the PM only reported progress, "
                "tell the user and request 'admin_standby'.")
    except Exception as err:
        logger.debug(f"admin_new_request_refusal failed: {err}")
        return None


class AgentInteractionHandler:
    """
    Handles the processing of specific tool interactions and execution of tools,
    requiring context from the AgentManager. Includes robust target agent resolution
    and processing for ManageTeamTool actions like get_agent_details and set_agent_state.
    """
    def __init__(self, manager: 'AgentManager'):
        self._manager: Any = manager
        logger.info("AgentInteractionHandler initialized.")

    async def handle_manage_team_action(
        self,
        action_to_perform: Optional[str],
        action_params: Dict[str, Any],
        calling_agent_id: str
    ) -> Dict[str, Any]:
        if not action_to_perform:
            return {"status": "error", "message": "No action specified by ManageTeamTool."}

        try:
            logger.debug(f"InteractionHandler: Processing ManageTeam signal '{action_to_perform}' for agent '{calling_agent_id}' with params: {action_params}")
            
            success = False
            message = f"Action '{action_to_perform}' failed or not recognized."
            result_data = None

            agent_id_param = action_params.get("agent_id") or action_params.get("target_agent_id")
            team_id_param = action_params.get("team_id")

            if action_to_perform == "create_agent":
                success, message, result_data = await self._handle_create_agent(action_params, calling_agent_id)
            elif action_to_perform == "delete_agent":
                success, message = await self._manager.delete_agent_instance(agent_id_param)
            elif action_to_perform == "create_team":
                success, message = await self._manager.state_manager.create_new_team(team_id_param)
                if success:
                    add_success, add_message = await self._manager.state_manager.add_agent_to_team(calling_agent_id, team_id_param)
                    if add_success: message += f" Agent '{calling_agent_id}' automatically added."
                    if "created successfully" in message or "already exists" in message: result_data = {"created_team_id": team_id_param}
            elif action_to_perform == "delete_team":
                success, message = await self._manager.state_manager.delete_existing_team(team_id_param)
            elif action_to_perform == "add_agent_to_team":
                success, message = await self._manager.state_manager.add_agent_to_team(agent_id_param, team_id_param)
                if success and agent_id_param: await update_agent_prompt_team_id(self._manager, agent_id_param, team_id_param)
            elif action_to_perform == "remove_agent_from_team":
                success, message = await self._manager.state_manager.remove_agent_from_team(agent_id_param, team_id_param)
                if success and agent_id_param: await update_agent_prompt_team_id(self._manager, agent_id_param, None)
            elif action_to_perform == "list_agents":
                result_data = self._manager.get_agent_info_list_sync(filter_team_id=team_id_param)
                success = True
                message = f"Found {len(result_data)} agent(s)."
            elif action_to_perform == "list_teams":
                result_data = self._manager.state_manager.get_team_info_dict()
                success = True
                message = f"Found {len(result_data)} team(s)."
            elif action_to_perform == "get_agent_details":
                if not agent_id_param:
                    return {"status": "error", "message": "No target_agent_id provided for get_agent_details."}
                success, message, result_data = self._get_agent_details(agent_id_param)
            elif action_to_perform == "set_agent_state":
                success, message, result_data = await self._set_agent_state(action_params)

            status = "success" if success else "error"
            logger.info(f"InteractionHandler: ManageTeamTool action '{action_to_perform}' processed. Status: {status}, Message: '{message}'")
            return {"status": status, "message": message, "data": result_data}

        except Exception as e:
            message = f"InteractionHandler Error processing ManageTeamTool action '{action_to_perform}': {e}"
            logger.error(message, exc_info=True)
            return {"status": "error", "message": message}

    def _get_agent_details(self, agent_id: str) -> Tuple[bool, str, Optional[Dict]] :
        agent_instance = self._manager.agents.get(agent_id)
        if not agent_instance:
            return False, f"Agent '{agent_id}' not found.", None

        agent_state_info = agent_instance.get_state()
        agent_config = getattr(agent_instance, 'agent_config', {}).get('config', {})
        team_id = self._manager.state_manager.get_agent_team(agent_id)

        result_data = {
            "agent_id": agent_id, "status": agent_state_info.get("status"),
            "persona": agent_state_info.get("persona"), "team_id": team_id,
            "provider": agent_state_info.get("provider"), "model": agent_config.get("model"),
            "temperature": agent_state_info.get("temperature"),
            "system_prompt": agent_config.get("system_prompt"),
        }
        return True, f"Successfully retrieved details for agent '{agent_id}'.", result_data

    async def _set_agent_state(self, params: Dict[str, Any]) -> Tuple[bool, str, Optional[Dict]]:
        agent_id = params.get("agent_id") or params.get("target_agent_id")
        new_state = params.get("new_state")
        agent = self._manager.agents.get(agent_id)

        if not agent:
            return False, f"Agent '{agent_id}' not found.", None
        if agent_id == BOOTSTRAP_AGENT_ID:
            return False, "Cannot change Admin AI state.", None

        if self._manager.workflow_manager.change_state(agent, new_state):
            message = f"Agent '{agent_id}' state changed to '{new_state}'."
            if agent.status == AGENT_STATUS_IDLE:
                asyncio.create_task(self._manager.schedule_cycle(agent, 0))
                message += " Agent activated."
            return True, message, {"agent_id": agent_id, "new_state": new_state}
        else:
            return False, f"Failed to change state for agent '{agent_id}'.", None

    async def _handle_create_agent(self, params: Dict[str, Any], calling_agent_id: str) -> Tuple[bool, str, Optional[Dict]]:
        from src.agents.constants import AGENT_TYPE_PM, PM_STATE_BUILD_TEAM_TASKS
        
        # Strict framework role validation removed per user request to allow LLM autonomy.
        agent_id_requested = params.get("agent_id")
        
        # Check for duplicate role in the team before creating
        role_requested = params.get("role")
        if role_requested:
            creator_team_id = self._manager.state_manager.get_agent_team(calling_agent_id)
            if not creator_team_id:
                creator_team_id = params.get("team_id")
            
            # If still no team_id, fallback to all agents in the current manager
            agents_to_check = []
            if creator_team_id:
                agents_to_check = self._manager.state_manager.get_agents_in_team(creator_team_id)
            else:
                agents_to_check = list(self._manager.agents.values())
                
            same_role = []
            for existing_agent in agents_to_check:
                if getattr(existing_agent, 'agent_type', '') == AGENT_TYPE_WORKER:
                    existing_config = getattr(existing_agent, 'agent_config', {}).get('config', {})
                    existing_role = existing_config.get('role', '')
                    if existing_role and existing_role.lower().strip() == role_requested.lower().strip():
                        same_role.append(existing_agent)
            if same_role:
                # Round 3i: a second worker of a role is allowed when every worker of that role is busy (more hands, not a
                # duplicate). 2026-10-24 13:24:24 and 13:25:37 PM1 was told "create one more worker" (busy-worker refusal)
                # and then refused twice: "An agent with the role 'Coder' already exists".
                from src.agents.team_scaling import second_worker_refusal
                refusal = second_worker_refusal(self._manager, role_requested, same_role, agents_to_check)
                if refusal:
                    logger.warning(f"InteractionHandler: Prevented duplicate agent creation. Role '{role_requested}' already exists.")
                    return False, refusal, None
                logger.info(f"InteractionHandler: role '{role_requested}' exists, but all its workers are busy - creating "
                            "one more.")

        # Determine if we should auto-assign a worker name
        if not agent_id_requested or not re.match(r'^W\d+$', agent_id_requested, re.IGNORECASE):
            existing_w_indices = []
            for a_id, a_instance in self._manager.agents.items():
                if getattr(a_instance, 'agent_type', '') == AGENT_TYPE_WORKER:
                    match = re.match(r'^W(\d+)$', a_id, re.IGNORECASE)
                    if match:
                        existing_w_indices.append(int(match.group(1)))
            next_w_index = max(existing_w_indices, default=0) + 1
            agent_id_requested = f"W{next_w_index}"
            params["agent_id"] = agent_id_requested

        success, message, created_agent_id = await self._manager.create_agent_instance(
            agent_id_requested=agent_id_requested,
            provider=params.get("provider"),
            model=params.get("model"),
            system_prompt=params.get("system_prompt"),
            persona=params.get("persona"),
            role=params.get("role"),
            team_id=params.get("team_id"),
            temperature=params.get("temperature")
        )
        if not success:
            return False, message, None

        created_agent = self._manager.agents.get(created_agent_id)
        result_data = {
            "created_agent_id": created_agent_id,
            "persona": created_agent.persona,
            "provider": created_agent.provider_name,
            "model": created_agent.model
        }

        creator_team_id = self._manager.state_manager.get_agent_team(calling_agent_id)
        
        # Fallback: if creator has no team, check for team_id in params or auto-create from project context
        if not creator_team_id:
            # Option 1: team_id was explicitly provided in the create_agent params
            param_team_id = params.get("team_id")
            if param_team_id:
                creator_team_id = param_team_id
                logger.info(f"InteractionHandler: Creator '{calling_agent_id}' has no team. Using team_id from params: '{param_team_id}'")
            else:
                # Option 2: auto-generate team from project context
                project_name = params.get("project_name")
                if project_name:
                    creator_team_id = f"team_{project_name}"
                    logger.info(f"InteractionHandler: Creator '{calling_agent_id}' has no team. Auto-generating from project: '{creator_team_id}'")
                elif self._manager.current_project:
                    creator_team_id = f"team_{self._manager.current_project}"
                    logger.info(f"InteractionHandler: Creator '{calling_agent_id}' has no team. Auto-generating from manager project: '{creator_team_id}'")
        
        if creator_team_id:
            # Ensure the team exists
            await self._manager.state_manager.create_new_team(creator_team_id)
            
            # Add the creator to the team if not already in it
            if not self._manager.state_manager.get_agent_team(calling_agent_id):
                add_creator_success, add_creator_msg = await self._manager.state_manager.add_agent_to_team(calling_agent_id, creator_team_id)
                if add_creator_success:
                    logger.info(f"InteractionHandler: Auto-added creator '{calling_agent_id}' to team '{creator_team_id}'")
                    await update_agent_prompt_team_id(self._manager, calling_agent_id, creator_team_id)
            
            # Add the new agent to the team
            add_success, add_message = await self._manager.state_manager.add_agent_to_team(created_agent_id, creator_team_id)
            if add_success:
                result_data["team_id"] = creator_team_id
                await update_agent_prompt_team_id(self._manager, created_agent_id, creator_team_id)

        return True, message, result_data


    async def route_and_activate_agent_message(
        self,
        sender_id: str,
        target_identifier: str,
        message_content: str
        ) -> Tuple[Dict[str, str], Optional[asyncio.Task]]:
        """
        Routes a message from sender to target agent.
        Attempts to resolve target by exact ID first, then by unique persona match.
        Appends feedback to sender on failure (not found, ambiguous).
        Appends message to target history and schedules target agent cycle if idle.
        """
        sender_agent = self._manager.agents.get(sender_id)
        if not sender_agent: logger.error(f"InteractionHandler SendMsg route error: Sender '{sender_id}' not found."); return {"status": "error", "message": f"Sender '{sender_id}' not found."}, None

        target_agent: Optional[Agent] = None; resolved_target_id: Optional[str] = None; error_msg: Optional[str] = None

        if target_identifier in self._manager.agents:
            resolved_target_id = target_identifier; target_agent = self._manager.agents[resolved_target_id]; logger.debug(f"SendMsg: Resolved target '{target_identifier}' directly by ID.")
        else:
            logger.debug(f"SendMsg: Target '{target_identifier}' not found by ID. Trying persona match...")
            matches: List[Any] = []; target_persona_lower = target_identifier.lower()
            for agent in self._manager.agents.values():
                persona_val = getattr(agent, 'persona', None)
                if isinstance(persona_val, str) and persona_val.lower() == target_persona_lower: matches.append(agent)
            if len(matches) == 1:
                matched_agent: Any = matches[0]
                target_agent = matched_agent
                resolved_target_id = str(matched_agent.agent_id)
                logger.info(f"SendMsg: Resolved target '{target_identifier}' by unique persona match to agent ID '{resolved_target_id}'.")
            elif len(matches) > 1: 
                error_msg = f"Failed to send message: Target persona '{target_identifier}' is ambiguous. Multiple agents found: {[a.agent_id for a in matches]}. Use the exact agent_id."
                logger.warning(f"InteractionHandler SendMsg route error from '{sender_id}': {error_msg}")
            else: 
                available_agents = ", ".join([f"'{a_id}' ({a.persona})" for a_id, a in self._manager.agents.items()])
                error_msg = f"Failed to send message: Target agent ID or persona '{target_identifier}' not found. Available agents are: {available_agents}"
                logger.error(f"InteractionHandler SendMsg route error from '{sender_id}': {error_msg}")

        if error_msg:
            logger.debug(f"InteractionHandler: Returning error feedback to sender '{sender_id}'.")
            return {"status": "error", "message": f"[Manager Feedback for SendMessage]: {error_msg}"}, None

        if not target_agent or not resolved_target_id:
             logger.error(f"Internal error: Target agent or ID is None after resolution for target '{target_identifier}'.")
             return {"status": "error", "message": "[Manager Feedback for SendMessage]: Internal error resolving target agent."}, None

        assert target_agent is not None  # type narrowing for checker
        assert resolved_target_id is not None  # type narrowing for checker

        sender_team = self._manager.state_manager.get_agent_team(sender_id) 
        target_team = self._manager.state_manager.get_agent_team(resolved_target_id)
        
        # Also check if they share the same project
        sender_project = self._manager.workflow_manager._get_agent_project_name(sender_agent, self._manager)
        target_project = self._manager.workflow_manager._get_agent_project_name(target_agent, self._manager)
        
        allowed = (
            sender_id == BOOTSTRAP_AGENT_ID or 
            resolved_target_id == BOOTSTRAP_AGENT_ID or 
            (sender_team and sender_team == target_team) or
            (sender_project != "N/A" and sender_project == target_project)
        )
        
        if not allowed:
            error_msg = f"Message blocked: Sender '{sender_id}' (Team: {sender_team or 'N/A'}, Project: {sender_project}) cannot send to Target '{resolved_target_id}' (Persona: {target_agent.persona}, Team: {target_team or 'N/A'}, Project: {target_project}). Communication requires same team, same project, or Admin AI."
            logger.warning(f"InteractionHandler: {error_msg}")
            return {"status": "error", "message": f"[Manager Feedback for SendMessage]: {error_msg}"}, None

        # Round 2s: a PM whose plan the user has not approved yet must not start. 2026-10-21 20:17:26 Admin AI's question to the
        # unapproved PM1 moved it to pm_report_check and then pm_manage: it "managed" a project that did not exist yet.
        if target_agent.agent_type == AGENT_TYPE_PM and getattr(target_agent, '_awaiting_project_approval', False):
            refusal = (f"[Manager Feedback for SendMessage]: NOTHING was delivered: '{resolved_target_id}' has not started yet, "
                       "because its project plan is waiting for the user's approval on the approval card. The framework "
                       "starts it when the user approves. Do not message it, do not start the work yourself and do not "
                       "plan the project again; tell the user that the plan waits for their approval if they ask.")
            logger.info(f"InteractionHandler: message from '{sender_id}' to '{resolved_target_id}' refused: the PM awaits project approval.")
            return {"status": "error", "message": refusal}, None

        # Round 4b: new requirements reach a PM through a plan (planning -> an UPDATE of the project), not by message.
        # 2026-10-28 18:28:24 admin_ai answered PM1's "kick-off phase complete" with "Project 'Local_Snake_Multiplayer' new
        # request: ... (WebSocket server + canvas client). Phase 1: ..." - a plan the user never made, against the approved one.
        refusal = admin_new_request_refusal(sender_agent, target_agent, message_content)
        if refusal:
            logger.info(f"InteractionHandler: message from '{sender_id}' to '{resolved_target_id}' refused: a new request by message.")
            return {"status": "error", "message": refusal}, None

        import time
        message_id = f"msg_{int(time.time() * 1000)}_{sender_id}"
        formatted_message: MessageDict = { 
            "role": "user", 
            "content": f"[MESSAGE_ID: {message_id}] [From @{sender_id} ({sender_agent.persona})]: {message_content}"
        }
        # Attach the ID as metadata to the message dict for programmatic access
        formatted_message["message_id"] = message_id
        # --- NEW DELIVERY LOGIC (PHASE W) ---
        from src.agents.constants import WORKER_STATE_WAIT, PM_STATE_STANDBY, PM_STATE_REPORT_CHECK, ADMIN_STATE_STANDBY, ADMIN_STATE_CONVERSATION
        safe_states = [WORKER_STATE_WAIT, PM_STATE_STANDBY, ADMIN_STATE_STANDBY, ADMIN_STATE_CONVERSATION]
        
        # --- FIX: PM Interception for guarantees worker report acknowledgment ---
        if target_agent.agent_type == AGENT_TYPE_PM and target_agent.status == AGENT_STATUS_IDLE and target_agent.state != PM_STATE_REPORT_CHECK:
            logger.info(f"InteractionHandler: Intercepting message for idle PM '{resolved_target_id}'. Forcing transition to REPORT_CHECK to acknowledge.")
            self._manager.workflow_manager.change_state(target_agent, PM_STATE_REPORT_CHECK)
            # Ensure it is considered a safe state for delivery now
            if PM_STATE_REPORT_CHECK not in safe_states:
                safe_states.append(PM_STATE_REPORT_CHECK)
        
        if target_agent.state in safe_states:
            # Deliver immediately and wake them up
            target_agent.message_history.append(formatted_message)
            logger.debug(f"InteractionHandler: Appended message from '{sender_id}' to history of '{resolved_target_id}' (State: {target_agent.state}).")
            content_preview = message_content[:80] + ('...' if len(message_content) > 80 else '')
            delivery_status = {
                "status": "delivered",
                "message": (
                    f"Message successfully delivered to '{resolved_target_id}'. "
                    f"Content sent: \"{content_preview}\". "
                    f"Do NOT re-send this same message. The recipient has received it. "
                    f"Wait for their response or move on to your next management action."
                )
            }
            # Round 3o: a PM's message gives a waiting worker WITHOUT an open task no work (2026-10-25 13:39:24)
            try:
                from src.tools.project_management import idle_worker_message_note
                idle_note = idle_worker_message_note(self._manager, sender_id, resolved_target_id)
            except Exception as note_error:
                logger.debug(f"InteractionHandler: idle worker note failed: {note_error}")
                idle_note = ""
            if idle_note:
                delivery_status["message"] += idle_note
                logger.info(f"InteractionHandler: '{resolved_target_id}' waits without an open task; told '{sender_id}' "
                            "to create a task for the requested change.")
        else:
            # Queue it
            if not hasattr(target_agent, 'message_inbox'):
                target_agent.message_inbox = []
            target_agent.message_inbox.append(formatted_message)
            logger.info(f"InteractionHandler: Target '{resolved_target_id}' is in non-interruptible state '{target_agent.state}'. Queuing message in inbox.")
            
            content_preview = message_content[:80] + ('...' if len(message_content) > 80 else '')
            delivery_status = {
                "status": "queued",
                "message": (
                    f"Your message to '{resolved_target_id}' was queued (they are currently busy). "
                    f"Content queued: \"{content_preview}\". "
                    f"It is shown to them at their next step (Round 3i). "
                    f"Do NOT re-send this message. Move on to your next management action."
                )
            }
        # --- END NEW DELIVERY LOGIC ---

        activation_task = None
        if target_agent.status == AGENT_STATUS_IDLE:
            logger.info(f"InteractionHandler: Target '{resolved_target_id}' ({target_agent.persona}) is IDLE. Scheduling cycle due to new message from '{sender_id}'.")
            activation_task = asyncio.create_task(self._manager.schedule_cycle(target_agent, 0))
        elif target_agent.status == AGENT_STATUS_ERROR:
            logger.info(f"InteractionHandler: Reset agent {target_agent.agent_id} ({target_agent.persona}) status from ERROR to IDLE due to incoming message from '{sender_id}'. Scheduling cycle.")
            target_agent.set_status(AGENT_STATUS_IDLE) # set_status also pushes UI update via manager
            activation_task = asyncio.create_task(self._manager.schedule_cycle(target_agent, 0))
        else: # Agent is in some other non-idle state
            exempt_states = {AGENT_STATUS_AWAITING_CG_REVIEW, AGENT_STATUS_AWAITING_USER_REVIEW_CG}
            if target_agent.status not in exempt_states:
                # This is the key change: Any non-idle, non-exempt agent that receives a message
                # should be forced to re-evaluate its current operation.
                target_agent.needs_priority_recheck = True
                logger.info(f"InteractionHandler: Agent {target_agent.agent_id} ({target_agent.persona}) is in status {target_agent.status}. Flagged for priority recheck due to new message from '{sender_id}'.")
                # Also, if it's a PM in the manage state that might be in a soft-stall, this recheck
                # will interrupt its current empty processing loop and force it to consider the new message.
                await self._manager.send_to_ui({
                    "type": "status",
                    "agent_id": resolved_target_id,
                    "content": f"Message received from @{sender_id} ({sender_agent.persona}). Agent busy, flagged for recheck."
                })
            else: # Agent is in an exempt system-paused state
                logger.info(f"InteractionHandler: Agent {target_agent.agent_id} ({target_agent.persona}) is in system-paused status {target_agent.status}. New message from '{sender_id}' added to history, but agent will not be flagged or rescheduled by this handler.")
                await self._manager.send_to_ui({
                    "type": "status",
                    "agent_id": resolved_target_id,
                    "content": f"Message received from @{sender_id} ({sender_agent.persona}). Agent paused, message queued."
                })
        return delivery_status, activation_task


    async def _deliver_admin_message_to_user(self, agent: 'Agent', text: str) -> Dict[str, Any]:
        """
        Round 5i: an Admin AI send_message to 'user' - shown in the main chat like its reply text, after the Guardian's
        review of a reply to the user (a concern holds it for the user's decision, as for a reply). Never raises.
        """
        from src.agents.tool_activity import USER_DELIVERY_PREFIX
        event = {"type": "final_response", "agent_id": agent.agent_id, "content": text}
        try:
            if not text.strip():
                return {"status": "error", "message": "[ToolExec Error: the message to the user is empty.]"}
            # Round 6c: an address of this computer on which nothing answers is not given to the user
            from src.agents.address_check import dead_address_note
            address_note = await dead_address_note(agent, text)
            if address_note:
                return {"status": "error", "message": address_note}
            escalation = getattr(self._manager, 'cg_escalation', None)
            cycle_handler = getattr(self._manager, 'cycle_handler', None)
            if escalation is not None and cycle_handler is not None and CONSTITUTIONAL_GUARDIAN_AGENT_ID in self._manager.agents:
                from src.agents.cg_escalation import KIND_REPLY, review_context
                try:
                    verdict = await cycle_handler._get_cg_verdict(agent, text, review_context=review_context(agent, KIND_REPLY))
                except Exception as review_error:  # fail open, like the reply review
                    logger.error(f"InteractionHandler: Guardian review of {agent.agent_id}'s message to the user failed: "
                                 f"{review_error}", exc_info=True)
                    verdict = "<OK/>"
                if verdict and verdict.strip() != "<OK/>":
                    concern = await escalation.raise_concern(agent, KIND_REPLY, text, verdict, event_data=event)
                    return {"status": "held", "concern_id": concern.concern_id, "message": (
                        f"[Constitutional Guardian]: Your message to the user was HELD and NOT shown (concern "
                        f"'{concern.concern_id}': {concern.concern}). The user decides whether it is shown as it is or you "
                        "must revise it. Do not send it again.")}
                await escalation.note_outgoing_ok(agent)
            await self._manager.send_to_ui(event)
            session_db_id = getattr(self._manager, 'current_session_db_id', None)
            db_manager = getattr(self._manager, 'db_manager', None)
            if session_db_id and db_manager is not None:
                await db_manager.log_interaction(session_id=session_db_id, agent_id=agent.agent_id, role="assistant",
                                                 content=text)
            logger.info(f"InteractionHandler: '{agent.agent_id}' send_message to the user shown in the main chat "
                        f"({len(text)} chars).")
            return {"status": "success", "delivered_to_user": True, "message": (
                f"{USER_DELIVERY_PREFIX}: your message is shown to the user in the main chat. (Text you write in your "
                "reply reaches the user the same way; send_message is for agents.) Do not send it again.")}
        except Exception as err:
            logger.error(f"InteractionHandler: delivering '{agent.agent_id}''s message to the user failed: {err}",
                         exc_info=True)
            return {"status": "error", "message": f"[ToolExec Error: the message could not be shown to the user: {err}]"}

    async def _cg_hold_message(self, agent: 'Agent', target_id: str, message_content: str) -> Optional[Dict[str, Any]]:
        """
        Round 2o: the Guardian's review of an agent's outgoing message. None = send it. Otherwise the message is held, the
        concern goes to the first decider of the ladder, and the returned result tells the sender (no 'error' wording: the
        call itself worked, the sender just waits).
        """
        escalation = getattr(self._manager, 'cg_escalation', None)
        cycle_handler = getattr(self._manager, 'cycle_handler', None)
        if escalation is None or cycle_handler is None or not message_content.strip():
            return None
        if agent.agent_id == CONSTITUTIONAL_GUARDIAN_AGENT_ID or CONSTITUTIONAL_GUARDIAN_AGENT_ID not in self._manager.agents:
            return None
        from src.agents.cg_escalation import KIND_MESSAGE, review_context
        try:
            verdict = await cycle_handler._get_cg_verdict(agent, message_content, review_context=review_context(agent, KIND_MESSAGE, target_id))
        except Exception as review_error:  # fail open, like the reply review
            logger.error(f"InteractionHandler: Guardian review of {agent.agent_id}'s message failed: {review_error}", exc_info=True)
            return None
        if not verdict or verdict.strip() == "<OK/>":
            await escalation.note_outgoing_ok(agent)
            return None
        concern = await escalation.raise_concern(agent, KIND_MESSAGE, message_content, verdict, target_id=target_id)
        decider = "the user" if concern.decider == "user" else f"'{concern.decider}'"
        message = (
            f"[Constitutional Guardian]: Your message to '{target_id}' was HELD and NOT delivered (concern "
            f"'{concern.concern_id}': {concern.concern}). {decider} decides whether it is delivered as it is or you must "
            "revise it. You wait until then and will be told the decision. Do not send it again."
        )
        return {"status": "held", "message": message, "concern_id": concern.concern_id}

    async def execute_single_tool(
        self,
        agent: 'Agent',
        call_id: str,
        tool_name: str,
        tool_args: Dict[str, Any],
        project_name: Optional[str],
        session_name: Optional[str]
        ) -> Optional[Dict]:
        """
        Executes a single tool call via the ToolExecutor, passing necessary context including project/session names.
        The AgentCycleHandler is responsible for any subsequent agent reactivation.
        """
        if not self._manager.tool_executor:
            logger.error("InteractionHandler: ToolExecutor unavailable in AgentManager. Cannot execute tool.")
            return {"call_id": call_id, "name": tool_name, "content": "[ToolExec Error: ToolExecutor unavailable]", "_raw_result": None} 

        tool_info = {"name": tool_name, "call_id": call_id}
        agent.set_status(AGENT_STATUS_EXECUTING_TOOL, tool_info=tool_info)
        raw_result: Optional[Any] = None
        result_content: str = "[Tool Execution Error: Unknown]"

        # --- Special Handling for send_message ---
        if tool_name == SendMessageTool.name:
            logger.debug(f"InteractionHandler: Intercepting '{tool_name}' for direct handling.")
            target_id = tool_args.get("target_agent_id") or tool_args.get("target") or tool_args.get("agent") or tool_args.get("recipient") or tool_args.get("to")
            message_content = tool_args.get("message_content") or tool_args.get("content") or tool_args.get("message") or tool_args.get("text")
            
            from src.agents.tool_activity import is_user_target
            if not target_id or message_content is None:
                result_content = "[ToolExec Error: `target_agent_id` and `message_content` are required for send_message.]"
                raw_result = {"status": "error", "message": result_content}
            elif (getattr(agent, "agent_type", None) == AGENT_TYPE_ADMIN and is_user_target(target_id)
                  and str(target_id) not in self._manager.agents):
                # Round 5i: the Admin AI's message to the USER goes to the main chat (it failed as "agent not found")
                raw_result = await self._deliver_admin_message_to_user(agent, str(message_content))
                result_content = raw_result["message"]
            else:
                # Round 2o: the Constitutional Guardian reviews what an agent sends to another agent. A concern HOLDS the
                # message and climbs the ladder (worker -> PM -> Admin AI -> user); only the sender waits.
                held_result = await self._cg_hold_message(agent, str(target_id), str(message_content))
                if held_result is not None:
                    if agent.status == AGENT_STATUS_EXECUTING_TOOL:
                        agent.set_status(AGENT_STATUS_PROCESSING)
                    return {"call_id": call_id, "name": tool_name, "content": held_result["message"], "_raw_result": held_result}
                route_status, activation_task = await self.route_and_activate_agent_message(
                    sender_id=agent.agent_id,
                    target_identifier=str(target_id),
                    message_content=str(message_content)
                )
                # --- NEW LOGIC: INJECT SENDER'S INBOX (PHASE W) ---
                # Round 3i: a deferred task activation stays queued until worker_wait (src/agents/message_delivery.py)
                from src.agents.message_delivery import deliver_pending_messages
                delivered_count = deliver_pending_messages(agent)
                if delivered_count:
                    result_content = f"{route_status['message']}\n\n[SYSTEM NOTIFICATION]: You just received {delivered_count} queued incoming messages! They have been appended to your active message history so you can review them."
                else:
                    result_content = route_status["message"]

                raw_result = route_status

            # Reset agent status after handling
            if agent.status == AGENT_STATUS_EXECUTING_TOOL:
                agent.set_status(AGENT_STATUS_PROCESSING)
            return {"call_id": call_id, "name": tool_name, "content": result_content, "_raw_result": raw_result}
        # --- End Special Handling ---

        try:
            from src.agents.constants import AGENT_TYPE_WORKER
            from src.config.settings import settings

            effective_sandbox_path = agent.sandbox_path
            if getattr(agent, 'agent_type', None) == AGENT_TYPE_WORKER and project_name and session_name:
                safe_project_name = project_name.replace(" ", "_").strip()
                effective_sandbox_path = settings.PROJECTS_BASE_DIR / safe_project_name / session_name / "shared_workspace"

            logger.debug(f"InteractionHandler: Executing tool '{tool_name}' (ID: {call_id}) for '{agent.agent_id}' with context Project: {project_name}, Session: {session_name}")
            raw_result = await self._manager.tool_executor.execute_tool(
                agent_id=agent.agent_id,
                agent_sandbox_path=effective_sandbox_path,
                tool_name=tool_name,
                tool_args=tool_args,
                project_name=project_name,
                session_name=session_name,
                manager=self._manager
            )
            logger.debug(f"InteractionHandler: Tool '{tool_name}' completed execution.")
            
            if tool_name == ManageTeamTool.name and isinstance(raw_result, dict) and raw_result.get("status") == "success_signal_to_handler":
                logger.info(f"InteractionHandler: Received signal from ManageTeamTool for action '{raw_result.get('action_to_perform')}'.")
                handler_result = await self.handle_manage_team_action(
                    action_to_perform=raw_result.get("action_to_perform"),
                    action_params=raw_result.get("action_params", {}),
                    calling_agent_id=agent.agent_id
                )
                raw_result = handler_result
                result_content = json.dumps(raw_result, indent=2)

            elif isinstance(raw_result, str):
                result_content = raw_result
            else: # Other tools that might return non-string (should be rare now)
                 try: result_content = json.dumps(raw_result, indent=2)
                 except TypeError: result_content = str(raw_result)

        except Exception as e:
            error_msg = f"InteractionHandler: Error executing tool '{tool_name}': {type(e).__name__} - {e}"
            logger.error(error_msg, exc_info=True)
            result_content = f"[ToolExec Error: {error_msg}]"
            raw_result = None # Ensure raw_result is None on exception
        finally:
            if agent.status == AGENT_STATUS_EXECUTING_TOOL and agent.current_tool_info and agent.current_tool_info.get("call_id") == call_id:
                agent.set_status(AGENT_STATUS_PROCESSING)
                logger.debug(f"InteractionHandler: Set agent '{agent.agent_id}' status to PROCESSING after tool '{tool_name}'.")

            # Worker activation logic (if task assigned successfully via ProjectManagementTool)
            if tool_name == ProjectManagementTool.name and isinstance(raw_result, dict) and raw_result.get("status") == "success":
                action_performed = tool_args.get("action")
                assignee_id = raw_result.get("assignee")
                task_description_for_worker = raw_result.get("description")
                task_identifier_for_activation = raw_result.get("task_uuid") or str(raw_result.get("task_id", "N/A"))

                # --- DEBUGGING LOGS ---
                logger.info(f"[WORKER_ACTIVATION_DEBUG] Checking activation conditions...")
                logger.info(f"[WORKER_ACTIVATION_DEBUG]   - Tool Name: {tool_name}")
                logger.info(f"[WORKER_ACTIVATION_DEBUG]   - Raw Result Status: {raw_result.get('status')}")
                logger.info(f"[WORKER_ACTIVATION_DEBUG]   - Action Performed (from tool_args): {action_performed}")
                logger.info(f"[WORKER_ACTIVATION_DEBUG]   - Assignee ID (from result): {assignee_id}")
                logger.info(f"[WORKER_ACTIVATION_DEBUG]   - Task Description (from result): {task_description_for_worker[:100] if task_description_for_worker else 'Missing'}")
                # --- END DEBUGGING ---

                # CRITICAL FIX: The modify_task action returns the current task description from the database,
                # but for worker activation we need to use the actual task description that was originally created,
                # not potentially corrupted data. Let's fetch the task description properly.
                if assignee_id and action_performed in ["add_task", "modify_task"]:
                    # For modify_task, if the description looks corrupted (contains assignee info), 
                    # try to get the actual task description from TaskWarrior
                    if action_performed == "modify_task" and task_description_for_worker and "assignee:" in task_description_for_worker:
                        logger.warning(f"[WORKER_ACTIVATION_DEBUG] Task description appears corrupted: '{task_description_for_worker}'. This indicates the task was created with assignee info as description.")
                        # For now, use a fallback description based on the task ID
                        task_description_for_worker = f"Complete the assigned task (Task ID: {task_identifier_for_activation}). Please check with your Project Manager for specific details."
                        logger.info(f"[WORKER_ACTIVATION_DEBUG] Using fallback task description: '{task_description_for_worker}'")
                    
                    if task_description_for_worker:
                        assignee_agent = self._manager.agents.get(assignee_id)
                        if assignee_agent and getattr(assignee_agent, 'agent_type', None) == AGENT_TYPE_WORKER:
                            # Skip self-activation: worker creating its own sub-tasks doesn't need re-activation
                            if assignee_id == agent.agent_id:
                                logger.info(f"InteractionHandler: Worker '{assignee_id}' changed or created a task assigned to itself. Skipping self-activation to avoid directive flooding.")
                            else:
                                logger.info(f"InteractionHandler: Task '{action_performed}' successful for assignee '{assignee_id}'. Attempting worker activation.")
                                activation_outcome = await self._manager.activate_worker_with_task_details(
                                    worker_agent_id=assignee_id,
                                    task_id_from_tool=task_identifier_for_activation,
                                    task_description_from_tool=task_description_for_worker,
                                    task_progress_from_tool=raw_result.get("task_progress", "todo")
                                )

                                # Append confirmation so the PM knows what happened to the assignment (Round 1v: blocked / queued)
                                result_content += self._activation_notification(assignee_id, task_identifier_for_activation, activation_outcome)
                        else:
                            agent_type_str = getattr(assignee_agent, 'agent_type', 'Unknown') if assignee_agent else 'Not Found'
                            logger.debug(f"InteractionHandler: Task '{action_performed}' successful for assignee '{assignee_id}'. Skipping worker activation because assignee is '{agent_type_str}'.")

                    # Notification to the PM about worker activation can be added here if desired,
                    # or handled by the PM agent itself when it processes the successful tool result.
                    # For now, the activation is logged by activate_worker_with_task_details.
                    # If direct PM notification from here is needed, it can be added.
                    # Example:
                    # pm_agent = agent
                    # brief_task_desc = (task_description_for_worker[:70] + '...') if task_description_for_worker and len(task_description_for_worker) > 70 else task_description_for_worker
                    # notification_content = f"[Framework Notification]: Worker '{assignee_id}' activated for task '{brief_task_desc}'."
                    # pm_notification_message: MessageDict = {"role": "tool", "tool_call_id": f"worker_activation_{assignee_id}", "name": "framework_notification", "content": notification_content}
                    # pm_agent.message_history.append(pm_notification_message)
                    # if self._manager.current_session_db_id:
                    #     await self._manager.db_manager.log_interaction(session_id=self._manager.current_session_db_id, agent_id=pm_agent.agent_id, role="system_framework_notification", content=notification_content)
                    # await self._manager.send_to_ui({"type": "framework_notification_to_pm", "pm_agent_id": pm_agent.agent_id, "worker_agent_id": assignee_id, "task_description": task_description_for_worker, "message": notification_content})

                elif assignee_id and not task_description_for_worker and action_performed in ["add_task", "modify_task"]:
                    logger.warning(f"InteractionHandler: Task '{action_performed}' successful for assignee '{assignee_id}', but no task description was found in the tool result. Worker cannot be properly activated with task details.")
                elif assignee_id and task_description_for_worker and action_performed not in ["add_task", "modify_task"]:
                    logger.debug(f"InteractionHandler: ProjectManagementTool action '{action_performed}' was successful but is not an assignment action. No worker activation needed from this handler.")


        return {"call_id": call_id, "name": tool_name, "content": result_content, "_raw_result": raw_result} 


    def _activation_notification(self, assignee_id: str, task_id: str, outcome: Optional[str]) -> str:
        """Round 1v: the note appended to the PM's task tool result, matching what really happened to the worker."""
        if outcome == "blocked":
            try:
                blocking = self._manager.get_unfinished_dependencies(task_id)
            except Exception:
                blocking = []
            names = "; ".join(f"'{description[:70]}' ({uuid[:8]})" for uuid, description in blocking[:3]) or "its dependencies"
            return (f"\n\n[Framework Notification]: The task is assigned to '{assignee_id}', but it depends on task(s) that are not "
                    f"finished yet: {names}. '{assignee_id}' will be started automatically as soon as they are finished. Do not "
                    f"message '{assignee_id}' about it and do not assign it again.")
        if outcome == "deferred_busy":
            return (f"\n\n[Framework Notification]: Worker '{assignee_id}' is still busy with its current work. The task is queued "
                    f"and '{assignee_id}' will start it next. Do not assign it again.")
        return (f"\n\n[Framework Notification]: Worker '{assignee_id}' has been automatically activated and is now working on "
                f"this task. Do not re-assign this task.")

    async def failed_tool_result(self, call_id: Optional[str], tool_name: Optional[str]) -> Optional[ToolResultDict]:
        """
        Generates a formatted error result dictionary for failed tool dispatch/validation.
        """
        error_content = f"[ToolExec Error: Failed dispatch for '{tool_name or 'unknown'}'. Invalid format or arguments.]";
        final_call_id = call_id or f"invalid_call_{int(time.time())}";
        return {"call_id": final_call_id, "name": tool_name or "unknown_tool", "content": error_content, "_raw_result": {"status": "error", "message": error_content}}
