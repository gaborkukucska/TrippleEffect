# START OF FILE src/agents/manager.py
import logging
logging.info("manager.py: Module loading started...")

import asyncio
from typing import Dict, Any, Optional, List, Tuple, Set
import json
import os
import traceback
import time
import uuid
import fnmatch
import copy
import re

logging.info("manager.py: Importing database_manager...")
from src.core.database_manager import db_manager, close_db_connection, Project as DBProject, Session as DBSession
logging.info("manager.py: Imported database_manager.")

logging.info("manager.py: Importing constants...")
from src.agents.assignable_work import assignment_hint_for  # Round 2h
from src.agents.tool_activity import PM_STANDBY_ALL_DONE_AUDIT_MESSAGE  # Round 4d
# Round 2l: folders left out of the workspace file listing a worker gets when it is activated
WORKSPACE_LISTING_SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".pytest_cache", ".venv", "venv",
                                         ".mypy_cache", ".te_background", "dist", "build"})
from src.agents.constants import (
    AGENT_STATUS_IDLE, AGENT_STATUS_ERROR, BOOTSTRAP_AGENT_ID, ADMIN_STATE_CONVERSATION,
    AGENT_TYPE_PM, AGENT_TYPE_WORKER, PM_STATE_WORK, PM_STATE_MANAGE, PM_STATE_STARTUP,
    PM_STATE_STANDBY, WORKER_STATE_WORK, WORKER_STATE_WAIT, PM_STATE_REPORT_CHECK,
    AGENT_STATUS_AWAITING_USER_REVIEW_CG, # Added for CG concern resolution
    PM_STATE_AUDIT,  # Round 4d: used by _check_pm_completion_status (a NameError before) and the standby audit move
)
logging.info("manager.py: Imported constants.")

logging.info("manager.py: Importing Agent core...")
from src.agents.core import Agent
logging.info("manager.py: Imported Agent core.")

logging.info("manager.py: Importing CycleContext...")
from src.agents.cycle_components.cycle_context import CycleContext
logging.info("manager.py: Imported CycleContext.")

logging.info("manager.py: Importing settings...")
from src.config.settings import settings, model_registry, BASE_DIR
logging.info("manager.py: Imported settings.")

logging.info("manager.py: Importing websocket_manager...")
from src.api.websocket_manager import broadcast
logging.info("manager.py: Imported websocket_manager.")

logging.info("manager.py: Importing ToolExecutor...")
from src.tools.executor import ToolExecutor
logging.info("manager.py: Imported ToolExecutor.")

logging.info("manager.py: Importing state_manager...")
from src.agents.state_manager import AgentStateManager
logging.info("manager.py: Imported state_manager.")
logging.info("manager.py: Importing session_manager...")
from src.agents.session_manager import SessionManager
logging.info("manager.py: Imported session_manager.")
logging.info("manager.py: Importing interaction_handler...")
from src.agents.interaction_handler import AgentInteractionHandler
logging.info("manager.py: Imported interaction_handler.")
logging.info("manager.py: Importing cycle_handler...")
from src.agents.cycle_handler import AgentCycleHandler
logging.info("manager.py: Imported cycle_handler.")
logging.info("manager.py: Importing loop_coordinator...")
from src.agents.loop_coordinator import LoopCoordinator
logging.info("manager.py: Imported loop_coordinator.")
logging.info("manager.py: Importing performance_tracker...")
from src.agents.performance_tracker import ModelPerformanceTracker
logging.info("manager.py: Imported performance_tracker.")
logging.info("manager.py: Importing provider_key_manager...")
from src.agents.provider_key_manager import ProviderKeyManager
logging.info("manager.py: Imported provider_key_manager.")

logging.info("manager.py: Importing agent_lifecycle...")
from src.agents import agent_lifecycle # Imports the module
logging.info("manager.py: Imported agent_lifecycle.")
logging.info("manager.py: Importing failover_handler...")
from src.agents.failover_handler import handle_agent_model_failover
logging.info("manager.py: Imported failover_handler.")
logging.info("manager.py: Importing workflow_manager...")
from src.agents.workflow_manager import AgentWorkflowManager # Ensures this is imported
logging.info("manager.py: Imported workflow_manager.")

from pathlib import Path

logging.info("manager.py: Importing BaseLLMProvider...")
from src.llm_providers.base import BaseLLMProvider
logging.info("manager.py: Imported BaseLLMProvider.")

logger = logging.getLogger(__name__)

DEFAULT_PROJECT_NAME = "DefaultProject"

def prefer_started_tasks(tasks, current_task_id, started_progress):
    """Round 5e: ready tasks in the order a worker takes them - its current task, then tasks it has started, then the rest."""
    def rank(task):
        try:
            from src.utils.task_utils import get_task_field
            progress = str(get_task_field(task, 'task_progress', '') or '').strip().lower()
        except Exception:
            progress = ''
        try:
            uuid_value = str(task['uuid'])
        except Exception:
            uuid_value = ''
        return (0 if current_task_id and uuid_value == str(current_task_id) else 1, 0 if progress in started_progress else 1)
    return sorted(tasks, key=rank)


# Round 6d: the client id of the framework's own startup instruction to the Admin AI (not typed by the user)
STARTUP_CLIENT_ID = "system_init"


def stuck_answer_note(decisions: List[Any]) -> str:
    """Round 6f: what the Admin AI is told when the user's next message answers stuck-task notice(s)."""
    lines = ["[Framework]: the user's NEXT message answers the stuck-task notice(s) the user was shown (all agents were "
             "paused until now):"]
    lines += [f"- {getattr(d, 'notice', '')}" for d in decisions]
    lines.append("Carry out the user's decision about the task(s): tell the PM what to change (the task's description or "
                 "files, who works on it) or to cancel it, and tell the user in one short reply what you did.")
    return "\n".join(lines)


class AgentManager:
    def __init__(self, websocket_manager: Optional[Any] = None): # websocket_manager is no longer used here
        self.bootstrap_agents: List[str] = []
        self.agents: Dict[str, Agent] = {}
        self.send_to_ui_func = broadcast
        self.current_project: Optional[str] = None
        self.current_session: Optional[str] = None
        self.db_manager = db_manager
        self.current_project_db_id: Optional[int] = None
        self.current_session_db_id: Optional[int] = None
        self.local_api_usage_round_robin_index: Dict[str, int] = {}
        self.available_local_providers_list: Dict[str, List[str]] = {}
        
        logger.info("AgentManager __init__: Instantiating ProviderKeyManager...")
        self.key_manager = ProviderKeyManager(settings.PROVIDER_API_KEYS, settings)
        logger.info("AgentManager __init__: Instantiating ToolExecutor...");
        self.tool_executor = ToolExecutor()
        logger.info(f"AgentManager __init__: ToolExecutor instantiated with tools: {list(self.tool_executor.tools.keys())}")
        
        logger.info("AgentManager __init__: Instantiating AgentStateManager...");
        self.state_manager = AgentStateManager(self)
        logger.info("AgentManager __init__: Instantiating SessionManager...");
        self.session_manager = SessionManager(self, self.state_manager)
        
        logger.info("AgentManager __init__: Instantiating AgentWorkflowManager...");
        self.workflow_manager = AgentWorkflowManager() 
        
        logger.info("AgentManager __init__: Instantiating AgentInteractionHandler...");
        self.interaction_handler = AgentInteractionHandler(self)
        logger.info("AgentManager __init__: Instantiating AgentCycleHandler...")
        self.cycle_handler = AgentCycleHandler(self, self.interaction_handler) 
        # Round 2o: Constitutional Guardian concerns climb worker -> PM -> Admin AI -> user (full pause only at the user)
        from src.agents.cg_escalation import CGEscalation
        self.cg_escalation = CGEscalation(self)
        # Round 2r: the watchdog resumes agents left in the 'error' status (src/agents/error_recovery.py)
        from src.agents.error_recovery import ErrorRecovery
        self.error_recovery = ErrorRecovery(self)

        logger.info("AgentManager __init__: Instantiating LoopCoordinator...")
        self.loop_coordinator = LoopCoordinator()
        
        logger.info("AgentManager __init__: Instantiating ModelPerformanceTracker...");
        self.performance_tracker = ModelPerformanceTracker()
        
        self.model_registry = model_registry

        self._ensure_projects_dir()
        self._pm_manage_task: Optional[asyncio.Task] = None
        self._cg_heartbeat_task: Optional[asyncio.Task] = None
        self._agent_cycle_locks: Dict[str, asyncio.Lock] = {}
        logger.info("AgentManager __init__: Initialized synchronously.")
        asyncio.create_task(self._ensure_default_db_session())
        asyncio.create_task(self.start_pm_manage_timer())
        asyncio.create_task(self.start_cg_heartbeat_timer())

    async def _ensure_default_db_session(self):
        if self.current_session_db_id is None:
             await self.set_project_session_context(DEFAULT_PROJECT_NAME, f"startup_{int(time.time())}")

    async def _initialize_local_provider_lists(self):
        logger.info("AgentManager: Initializing local provider lists...")
        if not hasattr(self.model_registry, 'available_models') or not self.model_registry.available_models:
            logger.warning("AgentManager: model_registry.available_models is not available or empty. Skipping local provider initialization.")
            return

        local_providers_by_base: Dict[str, List[str]] = {}

        for specific_provider_name in self.model_registry.available_models.keys():
            base_type = None
            is_local = False

            if specific_provider_name.startswith("ollama-local") or specific_provider_name == "ollama-proxy":
                base_type = "ollama"
                is_local = True
            elif specific_provider_name.startswith("litellm-local") or specific_provider_name == "litellm-proxy":
                base_type = "litellm"
                is_local = True

            if is_local and base_type:
                if base_type not in local_providers_by_base:
                    local_providers_by_base[base_type] = []
                local_providers_by_base[base_type].append(specific_provider_name)

        for base_type, providers in local_providers_by_base.items():
            sorted_providers = sorted(providers)
            self.available_local_providers_list[base_type] = sorted_providers
            self.local_api_usage_round_robin_index[base_type] = 0
            logger.info(f"AgentManager: Discovered local providers for base type '{base_type}': {sorted_providers}")

        logger.info("AgentManager: Local provider list initialization complete.")

    async def set_project_session_context(self, project_name: str, session_name: str, loading: bool = False):
        logger.info(f"Setting context. Project: {project_name}, Session: {session_name}, Loading: {loading}")
        if self.current_session_db_id is not None and not (loading and self.current_project == project_name and self.current_session == session_name):
            await self.db_manager.end_session(self.current_session_db_id) # type: ignore
            self.current_session_db_id = None; self.current_project_db_id = None
        self.current_project = project_name; self.current_session = session_name
        project_record = await self.db_manager.get_project_by_name(project_name)
        if not project_record: project_record = await self.db_manager.add_project(name=project_name)
        if not project_record or project_record.id is None:
            logger.error(f"Failed to get or create project DB record for '{project_name}'!"); return
        project_id = project_record.id
        self.current_project_db_id = project_id # type: ignore[reportAttributeAccessIssue]
        if loading:
            found_session_id = await self.db_manager.get_session_id_by_name(project_id, session_name) # type: ignore[reportArgumentType]
            if found_session_id: self.current_session_db_id = found_session_id # type: ignore[reportAttributeAccessIssue]
            else:
                 new_session_record = await self.db_manager.start_session(project_id, session_name) # type: ignore[reportArgumentType]
                 if new_session_record and new_session_record.id: self.current_session_db_id = new_session_record.id # type: ignore[reportAttributeAccessIssue]
                 else: logger.error(f"Failed to create new DB session record for loaded session '{project_name}/{session_name}'!")
        else:
            session_record = await self.db_manager.start_session(project_id, session_name) # type: ignore[reportArgumentType]
            if session_record and session_record.id: self.current_session_db_id = session_record.id # type: ignore[reportAttributeAccessIssue]
            else: logger.error(f"Failed to start new DB session record for '{session_name}'!")
        logger.info(f"DB Context: ProjectID={self.current_project_db_id}, SessionID={self.current_session_db_id}")

    def _ensure_projects_dir(self):
        try: settings.PROJECTS_BASE_DIR.mkdir(parents=True, exist_ok=True)
        except Exception as e: logger.error(f"Error creating projects dir {settings.PROJECTS_BASE_DIR}: {e}", exc_info=True)

    async def initialize_bootstrap_agents(self):
        await agent_lifecycle.initialize_bootstrap_agents(self)
        if self.current_session_db_id is not None:
            for agent_id in self.bootstrap_agents:
                agent = self.agents.get(agent_id)
                if agent: await self.db_manager.add_agent_record(session_id=self.current_session_db_id, agent_id=agent.agent_id, persona=agent.persona, model_config_dict=agent.agent_config.get("config", {}))
        else: logger.warning("Cannot log bootstrap agent DB records: current_session_db_id is None.")
        
        # Proactively start Admin AI so its greeting is ready
        admin_agent = self.agents.get("admin_ai")
        if admin_agent:
            logger.info("Backend: Proactively starting Admin AI greeting sequence.")
            asyncio.create_task(self.handle_user_message("[System: Backend initialized, begin proactive startup sequence. Introduce yourself briefly.]", client_id=STARTUP_CLIENT_ID))

    async def create_agent_instance( self, agent_id_requested: Optional[str], provider: Optional[str], model: Optional[str], system_prompt: str, persona: str, team_id: Optional[str] = None, temperature: Optional[float] = None, **kwargs ) -> Tuple[bool, str, Optional[str]]:
        success, message, created_agent_id = await agent_lifecycle.create_agent_instance(self, agent_id_requested, provider, model, system_prompt, persona, team_id, temperature, **kwargs)
        if success and created_agent_id and self.current_session_db_id is not None:
            agent = self.agents.get(created_agent_id)
            if agent: await self.db_manager.add_agent_record(session_id=self.current_session_db_id, agent_id=agent.agent_id, persona=agent.persona, model_config_dict=agent.agent_config.get("config", {}))

            # FIX: Deactivate bootstrap project_manager_agent when a dynamic PM is created
            if agent and agent.agent_type == AGENT_TYPE_PM and created_agent_id not in self.bootstrap_agents:
                bootstrap_pm = self.agents.get("project_manager_agent")
                if bootstrap_pm and bootstrap_pm.agent_type == AGENT_TYPE_PM:
                    logger.info(f"AgentManager: Dynamic PM '{created_agent_id}' created. Deactivating bootstrap 'project_manager_agent' to prevent interference.")
                    bootstrap_pm.state = 'pm_idle'
                    bootstrap_pm.set_status(AGENT_STATUS_IDLE)

        elif success and created_agent_id: logger.warning(f"Agent '{created_agent_id}' created but cannot log to DB: current_session_db_id is None.")
        return success, message, created_agent_id

    async def delete_agent_instance(self, agent_id: str) -> Tuple[bool, str]:
        return await agent_lifecycle.delete_agent_instance(self, agent_id)

    async def schedule_cycle(self, agent: Agent, retry_count: int = 0) -> Optional[asyncio.Task]:
        if not agent:
            logger.error("Schedule cycle called with invalid Agent object.")
            return None
        # Round 2o: an agent whose message is held by a Constitutional Guardian concern waits for the decision, and no agent
        # starts a cycle while the user decides a concern (system pause). The cycle is started when the agent may run again.
        escalation = getattr(self, 'cg_escalation', None)
        block_reason = escalation.cycle_block_reason(agent) if escalation is not None else None
        if isinstance(block_reason, str) and block_reason:
            escalation.defer(agent, retry_count)
            logger.info(f"Manager: cycle for agent '{agent.agent_id}' not started now: {block_reason}. It starts when this ends.")
            return None
        logger.info(f"Manager: schedule_cycle ASYNC called for agent '{agent.agent_id}' (Retry: {retry_count}). Creating asyncio task...")
        try:
            loop = asyncio.get_running_loop()
            task = loop.create_task(self.cycle_handler.run_cycle(agent, retry_count))
            task_name = getattr(task, 'get_name', lambda: 'N/A')()
            logger.info(f"Manager: Successfully created asyncio task object {task_name} for agent '{agent.agent_id}' cycle.")
            return task
        except RuntimeError as loop_err:
            logger.error(f"Manager: FAILED to get running event loop for agent '{agent.agent_id}' cycle: {loop_err}. Scheduling may fail if not in async context.")
            # Fallback ensure_future might still work if loop is not yet running but will be
            asyncio.ensure_future(self.cycle_handler.run_cycle(agent, retry_count))
            return None # Task object might not be reliably available here
        except Exception as e:
            logger.error(f"Manager: FAILED to create asyncio task for agent '{agent.agent_id}' cycle: {e}", exc_info=True)
            return None

    async def handle_user_override(self, override_data: Dict[str, Any]):
        """Handle user override submission (stub)."""
        logger.warning("handle_user_override is not fully implemented in AgentManager.")
        pass

    async def handle_user_message(self, message: str, client_id: Optional[str] = None,
                                  stuck_decision_ids: Optional[List[str]] = None):
        if self.current_project is None or self.current_session_db_id is None:
            # Ensure default session context if none exists
            await self.set_project_session_context(DEFAULT_PROJECT_NAME, f"session_{int(time.time())}")

        # Log the user interaction first, regardless of processing outcome for AdminAI
        if self.current_session_db_id:
            await self.db_manager.log_interaction(session_id=self.current_session_db_id, agent_id="human_user", role="user", content=message)

        admin_agent = self.agents.get(BOOTSTRAP_AGENT_ID)
        if not admin_agent:
            logger.error(f"Admin AI '{BOOTSTRAP_AGENT_ID}' not found.")
            await self.send_to_ui({"type": "error", "agent_id": "manager", "content": "Admin AI unavailable."})
            return

        # Check for project approval command specifically for Admin AI
        # This regex will capture the PM agent ID from messages like "approve project PM1"
        approval_match = re.match(r"(?i)^approve project ([a-zA-Z0-9_.-]+)$", message.strip())

        if admin_agent.agent_id == BOOTSTRAP_AGENT_ID and approval_match:
            pm_agent_id_from_message = approval_match.group(1)
            pm_agent_to_check = self.agents.get(pm_agent_id_from_message)

            # Check if the PM agent exists and was awaiting approval.
            # The _awaiting_project_approval flag is set by ProjectCreationWorkflow
            # and cleared by the HTTP /approve endpoint *before* the PM is scheduled.
            # So, if this flag is still True here, it's an edge case or a different timing.
            # A more reliable check might be to see if the PM is in PM_STATE_STARTUP
            # and its _awaiting_project_approval flag was recently true or if the project is in a pending state.
            # For now, let's rely on the fact that the HTTP route should handle the primary approval.
            # This interception is mainly to prevent AdminAI from misinterpreting the user's echo of this command.

            if pm_agent_to_check:
                logger.info(f"Manager: Intercepted project approval message for PM '{pm_agent_id_from_message}'. "
                            f"PM activation is handled by the HTTP /approve endpoint. "
                            f"Admin AI will NOT be scheduled with this raw message.")

                # Round 2p: no acknowledgement here. This message only echoes the button; the HTTP /approve endpoint decides,
                # tells the user the real outcome in the chat and notes it in Admin AI's history. (2026-10-21 18:57:57 this
                # said "Project approved. PM PM1 will proceed." while the approval had been refused.)
                return  # <<< CRITICAL: Return early to prevent fall-through to default handling
            else:
                logger.warning(f"Manager: Approval message referenced PM '{pm_agent_id_from_message}' but no such agent exists. Passing to Admin AI for normal handling.")
                # Fall through to default handling below

        # Round 2s: "continue" / "new" typed while a plan waits for the existing-project choice is that choice
        if await self._apply_typed_approval_choice(message):
            return

        # Round 6f: while stuck tasks wait for the user's decision (the system is paused), the message typed is that decision:
        # the Admin AI is told which stuck task(s) it answers, and the system resumes once the message is in its history
        stuck = []
        escalation = getattr(self, 'cg_escalation', None)
        if client_id != STARTUP_CLIENT_ID and escalation is not None and hasattr(escalation, 'pending_stuck'):
            stuck = [d for d in escalation.pending_stuck() if stuck_decision_ids is None or d.decision_id in stuck_decision_ids]
            if stuck:
                admin_agent.message_history.append({"role": "system", "content": stuck_answer_note(stuck)})

        # Default message handling for Admin AI
        # Round 6b: marked as typed by the user - the framework sees whether it was answered (src/agents/user_answer.py)
        from src.agents.user_answer import user_message, WAITING_ATTR
        if client_id == STARTUP_CLIENT_ID:
            # Round 6d: the framework's startup instruction is no message the user typed: not marked, nothing waits for it
            typed = {"role": "user", "content": message}
        else:
            typed = user_message(message)
            setattr(admin_agent, WAITING_ATTR, typed)  # Round 6c: kept also when mark_message_read takes it out of the history
        if stuck:
            admin_agent.message_history.append(typed)
            for decision in stuck:   # the last one resumes the system: the Admin AI's cycle starts with the message
                await escalation.decide_stuck(decision.decision_id, "tell_admin")
            if admin_agent.status == AGENT_STATUS_IDLE:
                await self.schedule_cycle(admin_agent, 0)
            return
        if admin_agent.status == AGENT_STATUS_IDLE:
            admin_agent.message_history.append(typed)
            await self.schedule_cycle(admin_agent, 0)
        else:
            # Append to history even if busy, so it's there when it becomes idle
            admin_agent.message_history.append(typed)
            await self.push_agent_status_update(admin_agent.agent_id) # Update UI that it's busy
            await self.send_to_ui({
                "type": "status",
                "agent_id": admin_agent.agent_id,
                "content": f"Admin AI is currently {admin_agent.status}. Your message ('{message[:50]}...') has been queued."
            })

    def pending_approval_pms(self, project_name: Optional[str] = None) -> List[Agent]:
        """Round 2s: PMs whose project plan was never approved (still idle in pm_startup), optionally of one project."""
        pending = []
        for agent in list(self.agents.values()):
            if (getattr(agent, 'agent_type', None) == AGENT_TYPE_PM and getattr(agent, '_awaiting_project_approval', False)
                    and getattr(agent, 'state', None) == PM_STATE_STARTUP and getattr(agent, 'status', None) == AGENT_STATUS_IDLE):
                config = (getattr(agent, 'agent_config', None) or {}).get("config", {})
                if project_name is None or config.get("project_name_context") == project_name:
                    pending.append(agent)
        return pending

    async def _apply_typed_approval_choice(self, message: str) -> bool:
        """
        Round 2s: 2026-10-21 20:15:59 the user typed "continue" after the chat asked "choose 'continue' ... or 'new'"; it went
        to Admin AI, which then worked in an empty workspace and planned the project a second time. When exactly one plan
        waits for the existing-project choice, a message that is only that choice approves it. Returns True if it did.
        """
        from src.utils.project_folders import approval_choice_from_text
        choice = approval_choice_from_text(message)
        if not choice:
            return False
        waiting = [pm for pm in self.pending_approval_pms() if getattr(pm, '_existing_project_info', None)]
        if not waiting:
            # Round 3b: an update of a running project waits at its PM: "continue" approves it, "new" starts it as a new project
            updates = [agent for agent in list(self.agents.values())
                       if getattr(agent, 'agent_type', None) == AGENT_TYPE_PM and isinstance(getattr(agent, '_pending_update', None), dict)]
            if len(updates) == 1:
                waiting, choice = updates, ("update" if choice == "continue" else choice)
        if len(waiting) != 1:
            return False  # nothing to choose for (an ordinary "continue"), or ambiguous: Admin AI answers
        pm_agent = waiting[0]
        logger.info(f"Manager: the user typed '{message.strip()}': approving the plan of '{pm_agent.agent_id}' with choice '{choice}'.")
        # imported here: the API module imports this module
        from fastapi import HTTPException
        from src.api.http_routes import approve_project_start, tell_user_in_chat
        try:
            await approve_project_start(pm_agent.agent_id, mode=choice, manager=self)
        except HTTPException as err:
            await tell_user_in_chat(self, f"The project of {pm_agent.agent_id} was not started: {err.detail}", note_for_admin=False)
        except Exception as err:  # the user must hear about it, the chat must go on
            logger.error(f"Manager: approving '{pm_agent.agent_id}' with the typed choice failed: {err}", exc_info=True)
            await tell_user_in_chat(self, f"The project of {pm_agent.agent_id} was not started: {err}", note_for_admin=False)
        return True

    async def handle_agent_model_failover(self, agent_id: str, last_error_obj: Exception) -> bool:
        return await handle_agent_model_failover(self, agent_id, last_error_obj)

    async def push_agent_status_update(self, agent_id: str):
        agent = self.agents.get(agent_id)
        if agent: state = agent.get_state(); state["team"] = self.state_manager.get_agent_team(agent_id)
        else: state = {"status": "deleted", "team": None}; logger.warning(f"Cannot push status for unknown agent: {agent_id}")
        await self.send_to_ui({"type": "agent_status_update", "agent_id": agent_id, "status": state})

    async def send_to_ui(self, message_data: Dict[str, Any]):
        if not self.send_to_ui_func: logger.warning("UI broadcast func not set."); return
        
        # Add debug logging for agent_thought, agent_raw_response, and tool_result events
        event_type = message_data.get("type", "unknown")
        if event_type in ["agent_thought", "agent_raw_response", "tool_result"]:
            logger.info(f"Manager: Sending {event_type} event to UI for agent {message_data.get('agent_id', 'unknown')}")
        
        try: 
            await self.send_to_ui_func(json.dumps(message_data))
            if event_type in ["agent_thought", "agent_raw_response", "tool_result"]:
                logger.info(f"Manager: Successfully sent {event_type} event to UI via broadcast")
        except Exception as e: 
            logger.error(f"Error sending to UI: {e}. Data: {message_data}", exc_info=True)

    def get_agent_status(self) -> Dict[str, Dict[str, Any]]:
        return {aid: (ag.get_state() | {"team": self.state_manager.get_agent_team(aid)}) for aid, ag in self.agents.items()}

    async def save_session(self, project_name: str, session_name: Optional[str] = None) -> Tuple[bool, str]:
        if not session_name: session_name = f"session_{int(time.time())}"
        fs_success, fs_message = await self.session_manager.save_session(project_name, session_name)
        if not fs_success: return False, fs_message
        await self.set_project_session_context(project_name, session_name, loading=False)
        if not self.current_session_db_id: return True, f"{fs_message} but failed to update database session record."
        return True, f"{fs_message} Session context and DB record updated."

    async def load_session(self, project_name: str, session_name: str, preserve_agent_ids: Optional[List[str]] = None,
                           keep_chat: bool = False) -> Tuple[bool, str]:
        # Round 6b: preserve_agent_ids / keep_chat - the Admin AI opens a saved session itself (src/agents/session_open.py)
        fs_success, fs_message = await self.session_manager.load_session(
            project_name, session_name, preserve_agent_ids=preserve_agent_ids, keep_chat=keep_chat)
        if not fs_success: return False, fs_message
        await self.set_project_session_context(project_name, session_name, loading=True)
        if not self.current_session_db_id: fs_message += " (Warning: DB session record not found/created)"
        return True, fs_message

    def get_agent_info_list_sync(self, filter_team_id: Optional[str] = None) -> List[Dict[str, Any]]:
        info_list = []
        for agent_id, agent in self.agents.items():
             current_team = self.state_manager.get_agent_team(agent_id)
             if filter_team_id is not None and current_team != filter_team_id: continue
             state = agent.get_state(); info = {"agent_id": agent_id, "persona": state.get("persona"), "provider": state.get("provider"), "model": state.get("model"), "status": state.get("status"), "team": current_team}; info_list.append(info)
        return info_list

    async def cleanup_providers(self):
        logger.info("Manager: Cleaning up LLM providers, saving metrics, quarantine, stopping timers, closing DB...");
        await self.stop_pm_manage_timer()
        if self.current_session_db_id: await self.db_manager.end_session(self.current_session_db_id); self.current_session_db_id = None # type: ignore
        active_providers = {agent.llm_provider for agent in self.agents.values() if agent.llm_provider}
        provider_tasks = [asyncio.create_task(self._close_provider_safe(p)) for p in active_providers if hasattr(p, 'close_session')]
        all_cleanup_tasks = provider_tasks + [
            asyncio.create_task(self.performance_tracker.save_metrics()),
            asyncio.create_task(self.key_manager.save_quarantine_state())
        ]
        if all_cleanup_tasks: await asyncio.gather(*all_cleanup_tasks)
        await close_db_connection(); logger.info("Manager: Database connection closed.")

    async def _close_provider_safe(self, provider: BaseLLMProvider):
        try:
             if hasattr(provider, 'close_session') and callable(provider.close_session): await provider.close_session()
        except Exception as e: logger.error(f"Manager: Error closing session for {provider!r}: {e}", exc_info=True)

    async def _periodic_pm_manage_check(self):
        interval = settings.PM_MANAGE_CHECK_INTERVAL_SECONDS
        logger.info(f"Starting periodic agent watchdog check loop (Interval: {interval}s)...")
        while True:
            await asyncio.sleep(interval)
            logger.debug("Running periodic agent watchdog / PM manage check...")
            try:
                agents_snapshot = list(self.agents.values()) 
                for agent in agents_snapshot:
                    try:
                        # Round 2p: an agent whose cycle is running (e.g. while its history is summarized, status 'idle') is
                        # not stalled. 2026-10-21 18:15-18:33: W1 got "[Framework Watchdog]: You were detected as IDLE..."
                        # 5 times during summarization and 8 extra cycles were refused as "already running".
                        cycle_lock = getattr(self, '_agent_cycle_locks', {}).get(agent.agent_id)
                        if cycle_lock is not None and cycle_lock.locked():
                            continue
                        # Round 3l: an agent that waits for a Constitutional Guardian decision is not stalled. 2026-10-24
                        # 20:31-21:25 (user review of concern 'cg_1') W1, W3 and W4 got "[Framework Watchdog]: You were
                        # detected as IDLE ... Resuming cycle..." every minute - 54 notes each - and every reschedule was
                        # refused. The escalation starts their cycles when the decision is made.
                        block_reason = getattr(getattr(self, 'cg_escalation', None), 'cycle_block_reason', None)
                        if callable(block_reason) and block_reason(agent) is not None:
                            continue
                        # Round 2r: 2026-10-21 19:31:44 PM1 was set to 'error' after 3 failed tool calls and nothing ever
                        # resumed it; the run stood still. An agent in 'error' is resumed after a delay (limited per hour).
                        error_recovery = getattr(self, 'error_recovery', None)
                        if error_recovery is not None and await error_recovery.consider(agent):
                            continue
                        if (agent.agent_type == AGENT_TYPE_PM and
                            agent.status == AGENT_STATUS_IDLE and
                            agent.state == PM_STATE_MANAGE and 
                            not getattr(agent, '_awaiting_project_approval', False)):
                        
                            # Enhanced loop prevention: Check if agent is cycling too frequently
                            current_time = time.time()
                            last_check_time = getattr(agent, '_last_periodic_check_time', 0)
                            time_since_last_check = current_time - last_check_time
                        
                            # Track cycle frequency
                            if not hasattr(agent, '_periodic_cycle_count'):
                                agent._periodic_cycle_count = 0
                            if not hasattr(agent, '_periodic_cycle_window_start'):
                                agent._periodic_cycle_window_start = current_time
                            
                            # Reset counter if outside window (5 minutes)
                            if current_time - agent._periodic_cycle_window_start > 300:
                                agent._periodic_cycle_count = 0
                                agent._periodic_cycle_window_start = current_time
                        
                            # Check if agent is cycling too frequently (more than 20 times in 5 minutes)
                            if agent._periodic_cycle_count >= 20:
                                logger.error(f"PM '{agent.agent_id}' has been triggered {agent._periodic_cycle_count} times in the last 5 minutes. This indicates infinite looping. Forcing to error state.")
                                agent.set_status(AGENT_STATUS_ERROR)
                            
                                error_message = f"PM agent '{agent.agent_id}' has been cycling excessively ({agent._periodic_cycle_count} times in 5 minutes). Stopped to prevent infinite loop."
                                agent.message_history.append({"role": "system", "content": f"[Framework Error]: {error_message}"})
                            
                                if self.current_session_db_id:
                                    await self.db_manager.log_interaction(
                                        session_id=self.current_session_db_id,
                                        agent_id=agent.agent_id,
                                        role="system_error",
                                        content=error_message
                                    )
                            
                                await self.send_to_ui({"type": "error", "agent_id": agent.agent_id, "content": error_message})
                                continue
                        
                            # Add completion detection check before scheduling
                            if await self._check_pm_completion_status(agent):
                                logger.info(f"PM '{agent.agent_id}' project appears complete. Skipping periodic scheduling.")
                                continue
                            
                            # --- MODIFIED: Relax PM if no workers are waiting ---
                            has_waiting_workers = False
                            team_id = self.state_manager.get_agent_team(agent.agent_id)
                            if team_id:
                                for team_member in self.state_manager.get_agents_in_team(team_id):
                                    if getattr(team_member, 'agent_type', '') == AGENT_TYPE_WORKER and getattr(team_member, 'state', '') == WORKER_STATE_WAIT:
                                        has_waiting_workers = True
                                        break
                                    
                            has_inbox = hasattr(agent, 'message_inbox') and len(agent.message_inbox) > 0
                            # Round 2h: an idle worker and unassigned ready tasks also need the PM (2026-10-19: W1 idle in
                            # worker_startup, 5 unassigned tasks, PM never woken)
                            open_work_hint = None
                            if not has_waiting_workers and not has_inbox and getattr(agent, '_manage_cycle_cooldown_until', 0) <= current_time:
                                open_work_hint = assignment_hint_for(self, agent)
                        
                            if not has_waiting_workers and not has_inbox and not open_work_hint:
                                logger.debug(f"PM '{agent.agent_id}' is relaxing in MANAGE because no workers are waiting and no messages are queued.")
                                continue
                            # Round 5t: woken only because a worker waits - a confident decision model can skip the wake
                            if has_waiting_workers and not has_inbox and not open_work_hint:
                                from src.agents.decision_gates import pm_wake_needed
                                if not await pm_wake_needed(self, agent, "pm_manage"):
                                    continue

                            # --- ADD LOOP COORDINATOR CHECK ---
                            if not self.loop_coordinator.should_intervene(agent.agent_id, "pm_manage_check"):
                                logger.debug(f"PM '{agent.agent_id}' manage check blocked by LoopCoordinator cooldown.")
                                continue
                            self.loop_coordinator.record_intervention(agent.agent_id, "pm_manage_check")
                            # ----------------------------------

                            agent._periodic_cycle_count += 1
                            agent._last_periodic_check_time = current_time
                        
                            logger.info(f"PM '{agent.agent_id}' idle in MANAGE state (Workers waiting: {has_waiting_workers}, Inbox: {has_inbox}, Unassigned work: {bool(open_work_hint)}). Scheduling cycle by timer. (Count: {agent._periodic_cycle_count})")
                            if open_work_hint:
                                agent.message_history.append({"role": "system", "content": open_work_hint})
                            await self.schedule_cycle(agent, 0)
                    
                        # --- FIX: Wake PM from pm_standby if workers are waiting or inbox has messages ---
                        elif (agent.agent_type == AGENT_TYPE_PM and
                              agent.status == AGENT_STATUS_IDLE and
                              agent.state == PM_STATE_STANDBY and
                              not getattr(agent, '_awaiting_project_approval', False)):
                        
                            has_inbox = hasattr(agent, 'message_inbox') and len(agent.message_inbox) > 0
                        
                            # Check if workers in the team are in worker_wait (finished their task, need new assignment)
                            waiting_workers = []
                            team_id = self.state_manager.get_agent_team(agent.agent_id)
                            if team_id:
                                team_agents = self.state_manager.get_agents_in_team(team_id)
                                waiting_workers = [
                                    a for a in team_agents
                                    if a.agent_type == AGENT_TYPE_WORKER and a.state == WORKER_STATE_WAIT
                                ]
                        
                            has_waiting_workers = len(waiting_workers) > 0
                        
                            # Implement Backoff to prevent PM Standby oscillation:
                            # PMs can only be woken by waiting workers if enough time has passed (to prevent 1-second loops).
                            # Inbox messages bypass this backoff since they represent explicit new events.
                            current_time = time.time()
                            last_wake = getattr(agent, '_last_standby_wake_time', 0)
                        
                            # Track previously seen waiting workers to avoid waking for the same workers repeatedly.
                            # Round 4d: a worker that went back to worker_wait after the PM's last wake is new again
                            # (2026-10-28 23:38:11 W1 had been "seen" since 21:03 and never woke PM1 - 9.5 idle hours)
                            from src.agents.assignable_work import newly_waiting_workers, project_needs_audit
                            current_waiting_ids = {w.agent_id for w in waiting_workers}
                            new_waiting_ids = newly_waiting_workers(agent, waiting_workers, last_wake)

                            # Round 4d: every task finished and nobody working - the project is audited (once per result)
                            if current_time - last_wake > 60 and project_needs_audit(self, agent):
                                agent._last_standby_wake_time = current_time
                                agent._seen_waiting_workers = current_waiting_ids
                                if self.workflow_manager.change_state(agent, PM_STATE_AUDIT):
                                    logger.warning(f"Watchdog: PM '{agent.agent_id}' is in pm_standby, every task of its project "
                                                   "is finished and no worker works. Moved it to 'pm_audit'.")
                                    agent.message_history.append({"role": "system", "content": PM_STANDBY_ALL_DONE_AUDIT_MESSAGE})
                                    from src.utils.program_run_check import audit_run_note
                                    run_note = await audit_run_note(self)
                                    if run_note:
                                        agent.message_history.append({"role": "system", "content": run_note})
                                    await self.schedule_cycle(agent, 0)
                                continue

                            open_work_hint = None  # Round 2h
                            if has_inbox:
                                # Immediate wake
                                should_wake = True
                                logger.info(f"PM '{agent.agent_id}' has INBOX MESSAGES. Waking immediately.")
                            elif new_waiting_ids:
                                # Wake only if 60 seconds have passed since last standby wake
                                time_since_wake = current_time - last_wake
                                if time_since_wake > 60:
                                    should_wake = True
                                    # Round 5t: only waiting workers (no message, no unassigned ready work): a confident
                                    # decision model can skip the wake
                                    from src.agents.decision_gates import pm_wake_needed
                                    if assignment_hint_for(self, agent) is None and \
                                            not await pm_wake_needed(self, agent, "pm_standby"):
                                        continue
                                    # Round 4k: before the first wake last_wake is 0 ("backoff (1793371456.0s > 60s)")
                                    backoff_text = f"{time_since_wake:.1f}s > 60s" if last_wake else "no earlier wake"
                                    logger.info(f"PM '{agent.agent_id}' has NEW waiting workers ({new_waiting_ids}) and backoff ({backoff_text}) cleared. Waking.")
                                else:
                                    should_wake = False
                            elif current_time - last_wake > 60:
                                # Round 2h: unassigned ready tasks and an idle worker (in worker_startup or worker_wait) need the
                                # PM too; the same 60 s backoff (and the forced-standby cooldown stored in it) applies.
                                open_work_hint = assignment_hint_for(self, agent)
                                should_wake = bool(open_work_hint)
                                if should_wake:
                                    logger.info(f"PM '{agent.agent_id}' is in standby while unassigned tasks wait for an idle worker. Waking.")
                            else:
                                should_wake = False
                        
                            if should_wake:
                                # --- ADD LOOP COORDINATOR CHECK ---
                                if not self.loop_coordinator.should_intervene(agent.agent_id, "pm_wake_worker"):
                                    logger.debug(f"PM '{agent.agent_id}' standby wake blocked by LoopCoordinator cooldown.")
                                    continue
                                self.loop_coordinator.record_intervention(agent.agent_id, "pm_wake_worker")
                                # ----------------------------------

                                agent._last_standby_wake_time = current_time
                                # Update seen workers (only when we actually wake)
                                agent._seen_waiting_workers = current_waiting_ids
                            
                                reason = []
                                if has_inbox:
                                    reason.append(f"{len(agent.message_inbox)} inbox message(s)")
                                if new_waiting_ids:
                                    reason.append(f"{len(new_waiting_ids)} NEW worker(s) in worker_wait")
                                if open_work_hint:
                                    reason.append("unassigned tasks and idle worker(s)")
                                reason_str = " and ".join(reason)
                            
                                logger.warning(
                                    f"PM '{agent.agent_id}' is in pm_standby but has {reason_str}. "
                                    f"Waking PM back to pm_manage to prevent deadlock."
                                )
                            
                                # Transition PM back to pm_manage
                                wake_msg_parts = [
                                    f"[Framework System Message]: You were in standby, but {reason_str} require your attention.",
                                    "You have been reactivated to pm_manage. Review worker reports and assign new tasks as needed."
                                ]
                            
                                if has_waiting_workers:
                                    waiting_agent_ids = [w.agent_id for w in waiting_workers]
                                    ids_str = ", ".join(waiting_agent_ids)
                                    # Round 3d: the example was XML (the agents call tools natively) and every wake-up for a
                                    # waiting worker read as "find this worker a task": 2026-10-23 13:17, 13:29 and 14:03 PM1
                                    # created three "Update Project Documentation" tasks for the idle W2.
                                    wake_msg_parts.append(
                                        f"\nWorker(s) {ids_str} are waiting. Check what they finished: call `project_management` "
                                        f"with action=\"list_tasks\" and assignee_filter=\"{waiting_agent_ids[0]}\".")
                                    if not open_work_hint:
                                        try:
                                            open_work_hint = assignment_hint_for(self, agent)  # unassigned work for them?
                                        except Exception as hint_err:
                                            logger.debug(f"Watchdog: assignment hint for '{agent.agent_id}' failed: {hint_err}")
                                            open_work_hint = None
                                    if not open_work_hint:
                                        wake_msg_parts.append(
                                            "If no task is open for them, that is NORMAL while other workers finish: do NOT "
                                            "create a task just to keep them busy and do NOT give out a finished task again. "
                                            "If nothing needs a decision, request 'pm_standby'.")

                                wake_msg = " ".join(wake_msg_parts)
                                if open_work_hint:
                                    wake_msg += "\n" + open_work_hint
                            
                                agent.message_history.append({"role": "system", "content": wake_msg})
                                self.workflow_manager.change_state(agent, PM_STATE_MANAGE)
                                await self.schedule_cycle(agent, 0)
                            
                        # --- ADDED: Catch-all for STUCK agents that illegally dropped to IDLE ---
                        elif (agent.agent_type == AGENT_TYPE_PM and
                              agent.status == AGENT_STATUS_IDLE and
                              agent.state == PM_STATE_REPORT_CHECK and
                              not getattr(agent, '_awaiting_project_approval', False)):
                            logger.info(f"Watchdog: PM '{agent.agent_id}' is IDLE in 'pm_report_check'. Auto-advancing to 'pm_manage'.")
                            self.workflow_manager.change_state(agent, PM_STATE_MANAGE)
                            await self.schedule_cycle(agent, 0)

                        elif (agent.status == AGENT_STATUS_IDLE and
                              not getattr(agent, '_awaiting_project_approval', False)):
                        
                            import src.agents.constants as consts
                        
                            # States where it is INTENDED to be IDLE without a task
                            expected_idle_states = [
                                consts.WORKER_STATE_WAIT, consts.WORKER_STATE_STARTUP,
                                consts.PM_STATE_STANDBY, consts.PM_STATE_STARTUP, consts.PM_STATE_MANAGE,
                                consts.ADMIN_STATE_STANDBY, consts.ADMIN_STATE_STARTUP,
                                consts.ADMIN_STATE_CONVERSATION, consts.ADMIN_STATE_WORK_DELEGATED
                            ]
                        
                            if agent.state not in expected_idle_states:
                                logger.warning(
                                    f"Watchdog: Agent '{agent.agent_id}' is IDLE in an active state '{agent.state}'. "
                                    f"This indicates a stall, crash, or dropped event. Rescheduling..."
                                )
                                # Gently nudge the agent to wake it up
                                agent.message_history.append({"role": "system", "content": "[Framework Watchdog]: You were detected as IDLE while in an active working state. Resuming cycle..."})
                                await self.schedule_cycle(agent, 0)
                        
                            elif agent.state in (consts.WORKER_STATE_WAIT, consts.WORKER_STATE_STARTUP) and self.current_project and self.current_session:
                                # Workers in WAIT might have pending tasks assigned to them but got pushed here by the CG
                                # Watchdog will verify if they truly have no pending tasks.
                                try:
                                    from src.tools.project_management import ProjectManagementTool
                                    pm_tool = ProjectManagementTool()
                                    tw_instance = pm_tool._get_taskwarrior_instance(self.current_project, self.current_session)
                                    if tw_instance:
                                        # Round 1v: also covers workers whose first task was assigned while its dependencies were
                                        # still open (they stay in worker_startup); only tasks that are ready may start.
                                        from src.utils.task_utils import get_task_field, unfinished_dependencies
                                        pending_tasks = list(tw_instance.tasks.pending().filter(assignee=agent.agent_id))
                                        ready_tasks = [
                                            t for t in pending_tasks
                                            if str(get_task_field(t, 'task_progress', '')).strip().lower() != 'decomposed'
                                            and not unfinished_dependencies(t)
                                        ]
                                        if pending_tasks and not ready_tasks:
                                            logger.debug(f"Watchdog: Worker '{agent.agent_id}' has {len(pending_tasks)} pending task(s), all waiting for unfinished dependencies.")
                                        if ready_tasks:
                                            # Round 5e: the task the worker already works on comes first (2026-11-11 17:15-17:35:
                                            # W1 had two ready tasks and was sent from one to the other, through
                                            # worker_decompose, every three minutes)
                                            ready_tasks = prefer_started_tasks(
                                                ready_tasks, getattr(agent, 'current_task_id', None), self.STARTED_TASK_PROGRESS)
                                            target_task = ready_tasks[0]
                                            logger.warning(
                                                f"Watchdog: Worker '{agent.agent_id}' is in '{agent.state}' but has {len(ready_tasks)} pending task(s) ready to start! "
                                                f"Auto-activating for task '{target_task['uuid']}'."
                                            )
                                            await self.activate_worker_with_task_details(
                                                worker_agent_id=agent.agent_id,
                                                task_id_from_tool=target_task['uuid'],
                                                task_description_from_tool=target_task['description']
                                            )
                                except Exception as e:
                                    logger.warning(f"Watchdog: Non-fatal error checking pending tasks for worker '{agent.agent_id}': {e}")
                        
                    except Exception as e:
                        logger.error(f"Error processing agent {agent.agent_id} in watchdog: {e}", exc_info=True)
            except Exception as e: logger.error(f"Error during periodic PM manage check: {e}", exc_info=True)

    async def start_pm_manage_timer(self):
        if self._pm_manage_task is None or self._pm_manage_task.done():
            self._pm_manage_task = asyncio.create_task(self._periodic_pm_manage_check())
        else: logger.info("PM manage timer task already running.")

    async def stop_pm_manage_timer(self):
        if self._pm_manage_task and not self._pm_manage_task.done():
            self._pm_manage_task.cancel()
            try: await self._pm_manage_task
            except asyncio.CancelledError: logger.info("PM manage timer task cancelled.")
            self._pm_manage_task = None
        else: logger.info("PM manage timer task not running or already stopped.")

    async def _periodic_cg_check(self):
        interval = settings.CG_HEARTBEAT_INTERVAL_SECONDS
        threshold = settings.CG_STALLED_THRESHOLD_SECONDS
        logger.info(f"Starting periodic CG check loop (Interval: {interval}s, Threshold: {threshold}s)...")
        while True:
            await asyncio.sleep(interval)
            logger.debug("Running periodic CG check...")
            try:
                # Round 2o: the Guardian's oversight - undecided concerns climb the ladder, abandoned revisions are closed
                escalation = getattr(self, 'cg_escalation', None)
                if escalation is not None:
                    await escalation.check_timeouts()
                    if escalation.is_system_paused():
                        continue  # the user decides; Admin AI is paused too, so there is nobody else to tell
                agents_snapshot = list(self.agents.values())
                for agent in agents_snapshot:
                    if agent.status == AGENT_STATUS_AWAITING_USER_REVIEW_CG and agent.cg_review_start_time is not None:
                        stalled_time = time.time() - agent.cg_review_start_time
                        if stalled_time > threshold:
                            logger.warning(f"Agent '{agent.agent_id}' has been awaiting CG review for {stalled_time:.2f} seconds. Notifying Admin AI.")
                            # Reset the start time to avoid repeated notifications for the same stall
                            agent.cg_review_start_time = time.time()

                            admin_agent = self.agents.get(BOOTSTRAP_AGENT_ID)
                            if admin_agent:
                                message_content = f"[System Notification from Constitutional Guardian]: The agent '{agent.agent_id}' has been awaiting user review for over {threshold} seconds regarding a constitutional concern. You may need to inform the user or investigate."
                                admin_agent.message_history.append({
                                    "role": "system",
                                    "content": message_content
                                })
                                if admin_agent.status == AGENT_STATUS_IDLE:
                                    await self.schedule_cycle(admin_agent)
                                else:
                                    logger.info(f"Admin AI is busy, but CG stall notification for '{agent.agent_id}' was added to its queue.")
            except Exception as e:
                logger.error(f"Error during periodic CG check: {e}", exc_info=True)

    async def start_cg_heartbeat_timer(self):
        if self._cg_heartbeat_task is None or self._cg_heartbeat_task.done():
            self._cg_heartbeat_task = asyncio.create_task(self._periodic_cg_check())
        else:
            logger.info("CG heartbeat timer task already running.")

    async def stop_cg_heartbeat_timer(self):
        if self._cg_heartbeat_task and not self._cg_heartbeat_task.done():
            self._cg_heartbeat_task.cancel()
            try:
                await self._cg_heartbeat_task
            except asyncio.CancelledError:
                logger.info("CG heartbeat timer task cancelled.")
            self._cg_heartbeat_task = None
        else:
            logger.info("CG heartbeat timer task not running or already stopped.")

    @staticmethod
    def _awaiting_cg_decision(agent, action: str) -> bool:
        """
        Round 2b: True if the agent has a CG concern waiting for the user. The cg_awaiting_user_decision flag decides: only
        the CG concern flow sets and clears it, while the status can be overwritten elsewhere (2026-10-18 17:39: the status
        went back to 'idle', so 'Approve' was refused and the concern could never be resolved).
        """
        if not getattr(agent, 'cg_awaiting_user_decision', False):
            return False
        if agent.status != AGENT_STATUS_AWAITING_USER_REVIEW_CG:
            logger.warning(f"{action}: Agent '{agent.agent_id}' has a pending CG concern but status '{agent.status}'. Resolving it anyway.")
        return True

    async def resolve_cg_concern_approve(self, agent_id: str):
        agent = self.agents.get(agent_id)
        if not agent:
            logger.error(f"resolve_cg_concern_approve: Agent '{agent_id}' not found.")
            return False, f"Agent '{agent_id}' not found."

        if not self._awaiting_cg_decision(agent, "resolve_cg_concern_approve"):  # Round 2b
            logger.warning(f"resolve_cg_concern_approve: Agent '{agent_id}' is not awaiting user decision on a CG concern. Status: {agent.status}, Flag: {agent.cg_awaiting_user_decision}")
            return False, f"Agent '{agent_id}' is not in the correct state for this action."

        logger.info(f"User approved original output for agent '{agent_id}' despite CG concern.")

        # Round 2o: a held MESSAGE (escalated up the ladder) is delivered to its recipient; then the system resumes
        escalation = getattr(self, 'cg_escalation', None)
        concern = escalation.user_concern_for(agent_id) if escalation is not None else None
        if concern is not None and concern.kind == "message":
            agent.cg_original_text = None
            agent.cg_concern_details = None
            agent.cg_original_event_data = None
            agent.cg_awaiting_user_decision = False
            await escalation.release(concern, decided_by="user")
            await escalation.finish_user_review(agent_id, "approve")
            return True, f"Agent '{agent_id}''s held message was approved and delivered. Agents resumed."

        original_text = agent.cg_original_text
        original_event_data = agent.cg_original_event_data

        if original_text is not None and original_event_data is not None:
            # Process original output: Log to DB, Send to UI as original final_response
            if self.current_session_db_id: # Ensure session context for DB logging
                is_direct_response = not agent.message_history or not agent.message_history[-1].get("tool_calls")
                if is_direct_response: 
                     await self.db_manager.log_interaction(
                         session_id=self.current_session_db_id,
                         agent_id=agent.agent_id,
                         role="assistant",
                         content=original_text
                     )
            await self.send_to_ui(original_event_data) 

            if not any(msg['role'] == 'assistant' and msg['content'] == original_text for msg in reversed(agent.message_history[-2:])):
                 agent.message_history.append({"role": "assistant", "content": original_text})

        agent.cg_original_text = None
        agent.cg_concern_details = None
        agent.cg_original_event_data = None
        agent.cg_awaiting_user_decision = False
        agent.set_status(AGENT_STATUS_IDLE) 

        logger.info(f"Agent '{agent_id}' status set to IDLE after CG concern approval by user.") # Log message modified as per instruction (kept level as info)

        # New part: Re-process the approved output for workflows
        if original_text: # original_text is agent.cg_original_text, which was agent.last_response_for_cg_review
            logger.info(f"Re-processing user-approved output of agent '{agent_id}' for workflows (original output was: '{original_text[:100]}...').")
            # Create a new task for the workflow processing.
            # This ensures it doesn't block the current operation.
            asyncio.create_task(
                self.workflow_manager.process_agent_output_for_workflow(
                    manager=self, # process_agent_output_for_workflow expects manager as first arg
                    agent=agent,
                    llm_output=original_text # Parameter is named llm_output in the method
                )
            )
            logger.debug(f"Scheduled workflow processing task for agent '{agent_id}'.")
        else:
            logger.warning(f"Original text for agent '{agent_id}' was empty/None after CG concern approval; cannot process for workflows.")

        if escalation is not None:
            await escalation.finish_user_review(agent_id, "approve")  # Round 2o: settle the concern and resume all agents

        # Websocket updates would typically be here if this method directly sent them,
        # but status updates are pushed via agent.set_status and other UI messages directly.
        # The final return indicates success of this resolution step.
        return True, f"Agent '{agent_id}' output approved and processed. Workflow re-processing initiated if applicable."

    async def resolve_cg_concern_stop(self, agent_id: str):
        agent = self.agents.get(agent_id)
        if not agent:
            logger.error(f"resolve_cg_concern_stop: Agent '{agent_id}' not found.")
            return False, f"Agent '{agent_id}' not found."

        if not self._awaiting_cg_decision(agent, "resolve_cg_concern_stop"):  # Round 2b
            logger.warning(f"resolve_cg_concern_stop: Agent '{agent_id}' is not awaiting user decision on a CG concern. Status: {agent.status}, Flag: {agent.cg_awaiting_user_decision}")
            return False, f"Agent '{agent_id}' is not in the correct state for this action."

        logger.info(f"User stopped agent '{agent_id}' due to CG concern: {agent.cg_concern_details}")

        agent.set_status(AGENT_STATUS_ERROR)
        agent._stopped_by_user = True  # Round 2r: the watchdog's error recovery must not resume an agent the user stopped
        
        agent.cg_original_text = None
        agent.cg_concern_details = None
        agent.cg_original_event_data = None
        agent.cg_awaiting_user_decision = False

        escalation = getattr(self, 'cg_escalation', None)
        if escalation is not None:
            await escalation.finish_user_review(agent_id, "stop")  # Round 2o: the other agents resume
        
        return True, f"Agent '{agent_id}' stopped by user due to CG concern."

    async def resolve_stuck_task(self, decision_id: str, action: str, user_feedback: Optional[str] = None) -> Tuple[bool, str]:
        """
        Round 6f: the user's answer on a stuck-task card (CGEscalation.start_stuck_review), while the system is paused:
        'tell_admin' - the typed feedback goes to the Admin AI as the user's message, with the stuck task's facts;
        'keep_going' - nothing changes, the agents go on (the ladder reminds the user again if it stays stuck);
        'stop_worker' - the worker is stopped (like a Guardian concern's 'Stop agent') and its PM is told to give the task
        to someone else, change it or cancel it. The system resumes (when nothing else waits for the user).
        """
        escalation = getattr(self, 'cg_escalation', None)
        decision = escalation.get_stuck(decision_id) if escalation is not None and hasattr(escalation, 'get_stuck') else None
        choice = str(action or "").strip().lower()
        if decision is None or decision.status != "pending":
            logger.warning(f"resolve_stuck_task: no pending stuck-task decision '{decision_id}' (action '{choice}').")
            return False, f"There is no pending stuck-task decision '{decision_id}'."
        from src.agents.cg_escalation import STUCK_ACTIONS
        from src.agents.constants import CONSTITUTIONAL_GUARDIAN_AGENT_ID
        if choice not in STUCK_ACTIONS:
            return False, f"Unknown answer '{action}' (one of: {', '.join(STUCK_ACTIONS)})."
        what = f"{decision.agent_id}'s stuck {decision.description or 'task ' + decision.task_id}"
        if choice == "tell_admin":
            text = str(user_feedback or "").strip() or (
                f"Please decide what happens to {what}: change the task, give it to another worker, or drop it.")
            await self.handle_user_message(text, stuck_decision_ids=[decision.decision_id])
            return True, f"Your answer about {what} went to the Admin AI."
        admin_agent = self.agents.get(BOOTSTRAP_AGENT_ID)
        if choice == "stop_worker":
            worker = self.agents.get(decision.agent_id)
            if worker is not None:
                worker.set_status(AGENT_STATUS_ERROR)
                worker._stopped_by_user = True  # Round 2r: the watchdog's error recovery does not resume it
            note = (f"[Framework]: the USER STOPPED {decision.agent_id} - it was stuck on {decision.description or decision.task_id}. "
                    f"The task is still open: give it to another worker, change it or cancel it with project_management.")
            await escalation.decide_stuck(decision.decision_id, choice)
            if decision.pm_id and decision.pm_id in self.agents and getattr(self, 'interaction_handler', None) is not None:
                await self.interaction_handler.route_and_activate_agent_message(
                    sender_id=CONSTITUTIONAL_GUARDIAN_AGENT_ID, target_identifier=decision.pm_id, message_content=note)
            if admin_agent is not None:
                admin_agent.message_history.append({"role": "system", "content": note + " Its PM handles it - this is NOT "
                                                    "a new request from the user."})
            logger.info(f"resolve_stuck_task: the user stopped '{decision.agent_id}' (stuck on '{decision.task_id}').")
            return True, f"{decision.agent_id} was stopped; {decision.pm_id or 'its PM'} was told."
        await escalation.decide_stuck(decision.decision_id, choice)
        if admin_agent is not None:
            admin_agent.message_history.append({"role": "system", "content": (
                f"[Framework]: the user chose to let the team KEEP GOING on {what}; nothing changes. This is NOT a new "
                "request from the user.")})
        return True, f"The team keeps going on {what}."

    async def resolve_cg_concern_retry(self, agent_id: str, user_feedback: str):
        agent = self.agents.get(agent_id)
        if not agent:
            logger.error(f"resolve_cg_concern_retry: Agent '{agent_id}' not found.")
            return False, f"Agent '{agent_id}' not found."

        if not self._awaiting_cg_decision(agent, "resolve_cg_concern_retry"):  # Round 2b
            logger.warning(f"resolve_cg_concern_retry: Agent '{agent_id}' is not awaiting user decision on a CG concern. Status: {agent.status}, Flag: {agent.cg_awaiting_user_decision}")
            return False, f"Agent '{agent_id}' is not in the correct state for this action."

        logger.info(f"User requested retry for agent '{agent_id}' with feedback, following CG concern.")
        user_feedback = (user_feedback or "").strip() or "Rewrite it so that it no longer raises the Guardian's concern."

        # Round 2o: through the escalation ladder - the author revises (the new version is reviewed again), all agents resume
        escalation = getattr(self, 'cg_escalation', None)
        concern = escalation.user_concern_for(agent_id) if escalation is not None else None
        if concern is not None:
            agent.cg_original_text = None
            agent.cg_concern_details = None
            agent.cg_original_event_data = None
            agent.cg_awaiting_user_decision = False
            await escalation.request_revision(concern, decided_by="user", feedback=user_feedback)
            await escalation.finish_user_review(agent_id, "revise", feedback=user_feedback)
            logger.info(f"Agent '{agent_id}' will revise its held {concern.kind} with the user's feedback. Agents resumed.")
            return True, f"Agent '{agent_id}' will retry with feedback."

        feedback_message_content = (
            f"[Framework Feedback for Retry]\n"
            f"Your previous response was: '{agent.cg_original_text}'\n"
            f"A concern was raised by the Constitutional Guardian: '{agent.cg_concern_details}'\n"
            f"User Feedback: '{user_feedback}'\n"
            f"Please revise your response to address these points and retry your previous turn's objective."
        )
        
        agent.message_history.append({"role": "system", "content": feedback_message_content})
        
        agent.cg_original_text = None
        agent.cg_concern_details = None
        agent.cg_original_event_data = None
        agent.cg_awaiting_user_decision = False
        
        agent.set_status(AGENT_STATUS_IDLE) 

        await self.schedule_cycle(agent, retry_count=0) 
        
        logger.info(f"Agent '{agent_id}' set to IDLE and rescheduled for retry with user and CG feedback.")
        return True, f"Agent '{agent_id}' will retry with feedback."

    def get_unfinished_dependencies(self, task_id: Any) -> List[Tuple[str, str]]:
        """
        Round 1v: (uuid, description) of the tasks that task_id depends on and that are not finished yet.
        Returns [] when there are none, and also when the task cannot be read (fail open: never blocks by accident).
        """
        if not task_id or not self.current_project or not self.current_session:
            return []
        try:
            from src.tools.project_management import ProjectManagementTool, TASKLIB_AVAILABLE
            from src.utils.task_utils import unfinished_dependencies
            if not TASKLIB_AVAILABLE:
                return []
            tw_instance = ProjectManagementTool()._get_taskwarrior_instance(self.current_project, self.current_session)
            if not tw_instance:
                return []
            text = str(task_id).strip()
            task = tw_instance.tasks.get(id=int(text)) if text.isdigit() else tw_instance.tasks.get(uuid=text)
            return unfinished_dependencies(task)
        except Exception as e:
            logger.debug(f"AgentManager: Could not check dependencies of task '{task_id}': {e}")
            return []

    # Round 2d: progress values that mean the assigned worker has already started the task (set when it enters worker_work)
    STARTED_TASK_PROGRESS = frozenset({"doing", "in_progress"})

    def get_task_progress(self, task_id: Any) -> Optional[str]:
        """
        Round 2d: the task_progress of a task (lower-case), or None when it is not set or the task cannot be read.
        """
        if not task_id or not self.current_project or not self.current_session:
            return None
        try:
            from src.tools.project_management import ProjectManagementTool, TASKLIB_AVAILABLE
            from src.utils.task_utils import get_task_field
            if not TASKLIB_AVAILABLE:
                return None
            tw_instance = ProjectManagementTool()._get_taskwarrior_instance(self.current_project, self.current_session)
            if not tw_instance:
                return None
            text = str(task_id).strip()
            task = tw_instance.tasks.get(id=int(text)) if text.isdigit() else tw_instance.tasks.get(uuid=text)
            progress = get_task_field(task, 'task_progress')
            return str(progress).strip().lower() if progress else None
        except Exception as e:
            logger.debug(f"AgentManager: Could not read the progress of task '{task_id}': {e}")
            return None

    async def activate_worker_with_task_details(self, worker_agent_id: str, task_id_from_tool: str, task_description_from_tool: str, task_progress_from_tool: str = "todo") -> Optional[str]:
        """
        Activates a worker agent with specific task details, ensuring the task description
        is injected for its next cycle.
        Returns "activated", "deferred_busy" (worker busy; directive queued in its inbox), "blocked" (the task depends on
        unfinished tasks; the watchdog starts it once they are finished) or None (worker not found / not a worker).
        """
        worker_agent = self.agents.get(worker_agent_id)
        if not worker_agent:
            logger.error(f"AgentManager: Cannot activate worker '{worker_agent_id}'. Agent not found.")
            return

        if worker_agent.agent_type != AGENT_TYPE_WORKER:
            logger.error(f"AgentManager: Agent '{worker_agent_id}' is not a Worker. Cannot activate with task details.")
            return

        logger.info(f"AgentManager: Activating worker '{worker_agent_id}' for task ID '{task_id_from_tool}' with description: '{task_description_from_tool[:100]}...'")

        # --- Round 1v: a task whose dependencies are not finished must not start yet ---
        if task_progress_from_tool not in ["finished", "completed"]:
            blocking_dependencies = self.get_unfinished_dependencies(task_id_from_tool)
            if blocking_dependencies:
                logger.info(f"AgentManager: Task '{task_id_from_tool}' for worker '{worker_agent_id}' depends on {len(blocking_dependencies)} "
                            f"unfinished task(s) {[uuid for uuid, _ in blocking_dependencies]}. Activation deferred; the watchdog starts it "
                            f"once they are finished.")
                return "blocked"

        # --- BLOCK PREEMPTIVE ACTIVATION IF WORKER IS BUSY ---
        from src.agents.constants import WORKER_STATE_REPORT, WORKER_STATE_WORK, WORKER_STATE_DECOMPOSE
        if worker_agent.state in [WORKER_STATE_REPORT, WORKER_STATE_WORK, WORKER_STATE_DECOMPOSE]:
            logger.info(f"AgentManager: Worker '{worker_agent_id}' is currently in '{worker_agent.state}'. "
                        f"Task '{task_id_from_tool}' is assigned but activation is deferred. "
                        f"The worker will naturally pick it up after its current work/report.")
            
            # Queue the activation directive in the inbox so it's delivered when the state changes.
            # We also defer setting the context variables so the worker's current cycle isn't corrupted.
            if task_progress_from_tool in ["finished", "completed"]:
                directive_content = f"[Framework Directive]: The PM has marked your task '{task_description_from_tool}' as FINISHED. Please acknowledge this and transition your state to 'worker_report' or 'worker_wait' as appropriate."
            else:
                directive_content = f"[Framework Directive]: You have been assigned a new task: {task_description_from_tool}\nThe system prompt has been updated with this goal. You MUST now begin executing it (request state change to worker_decompose if currently waiting)."

            activation_msg_id = f"msg_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
            activation_message = {
                "role": "user",
                "content": directive_content,
                "message_id": activation_msg_id,
                "_deferred_task_description": task_description_from_tool,
                "_deferred_task_id": task_id_from_tool
            }
            if not hasattr(worker_agent, 'message_inbox'):
                worker_agent.message_inbox = []
            worker_agent.message_inbox.append(activation_message)

            return "deferred_busy" # Skip immediate state change and scheduling
        # --- END BLOCK ---

        worker_agent._injected_task_description = task_description_from_tool
        worker_agent._needs_initial_work_context = True
        worker_agent.current_task_id = task_id_from_tool # Store the task ID as well

        # Round 3z: a new task starts on the model the worker was configured with (after a failover switch)
        if task_progress_from_tool not in ["finished", "completed"] and isinstance(getattr(worker_agent, '_configured_model', None), dict):
            from src.agents.failover_handler import return_to_configured_model
            await return_to_configured_model(self, worker_agent, "a new task")

        # Round 2d: a task the worker has ALREADY STARTED (progress 'doing') is resumed in worker_work. On 2026-10-18 the
        # watchdog re-activated W1 twice for its own 'doing' task into worker_decompose, where replies are capped at
        # WORKER_DECOMPOSE_STATE_MAX_TOKENS (1024): W1 stayed there for 29 cycles and four complete-file replies were cut off.
        from src.agents.constants import WORKER_STATE_DECOMPOSE
        target_state = WORKER_STATE_DECOMPOSE
        resumed_progress = None
        if task_progress_from_tool not in ["finished", "completed"]:
            resumed_progress = self.get_task_progress(task_id_from_tool)
            if resumed_progress in self.STARTED_TASK_PROGRESS:
                try:
                    self.cycle_handler._handle_worker_task_tracking(worker_agent, WORKER_STATE_WORK, task_id_from_tool)
                    target_state = WORKER_STATE_WORK
                    logger.info(f"AgentManager: Task '{task_id_from_tool}' is already '{resumed_progress}'. Worker '{worker_agent_id}' resumes it in '{WORKER_STATE_WORK}' (no decomposition).")
                except ValueError as not_resumable:
                    logger.info(f"AgentManager: Task '{task_id_from_tool}' cannot be resumed in '{WORKER_STATE_WORK}' ({not_resumable}). Using '{WORKER_STATE_DECOMPOSE}'.")
                except Exception as resume_err:
                    logger.warning(f"AgentManager: Could not resume task '{task_id_from_tool}' for worker '{worker_agent_id}': {resume_err}. Using '{WORKER_STATE_DECOMPOSE}'.")

        # Ensure the agent is in the correct state and status to be scheduled
        self.workflow_manager.change_state(worker_agent, target_state) # This also sets status to IDLE if state changes
        if worker_agent.status != AGENT_STATUS_IDLE: # If state didn't change but status was e.g. ERROR
            worker_agent.set_status(AGENT_STATUS_IDLE)

        # --- Generate workspace file listing for shared awareness ---
        workspace_listing = ""
        try:
            from pathlib import Path
            if self.current_project and self.current_session:
                safe_project_name = re.sub(r'[^\w\-. ]', '_', self.current_project)
                workspace_path = settings.PROJECTS_BASE_DIR / safe_project_name / self.current_session / "shared_workspace"
                workspace_path.mkdir(parents=True, exist_ok=True)
                
                file_list = []
                for item in sorted(workspace_path.rglob("*")):
                    if item.is_file():
                        rel = item.relative_to(workspace_path)
                        # Round 2l: dependency, cache and framework folders are not the team's files (2026-10-20 16:29:
                        # 2502 files, the 50 shown were node_modules and the project's own files were cut off)
                        if set(rel.parts[:-1]) & WORKSPACE_LISTING_SKIP_DIRS:
                            continue
                        file_list.append(str(rel))
                if file_list:
                    workspace_listing = "\n\n[SHARED WORKSPACE FILES - already created by your team]\n" + "\n".join(f"  - {f}" for f in file_list[:50])
                    if len(file_list) > 50:
                        workspace_listing += f"\n  ... and {len(file_list) - 50} more files"
                    workspace_listing += "\nDo NOT recreate these files. Read them first if relevant to your task."
                    logger.info(f"AgentManager: Generated workspace listing ({len(file_list)} files) for worker '{worker_agent_id}'.")
        except Exception as e:
            logger.warning(f"AgentManager: Could not generate workspace listing for '{worker_agent_id}': {e}")

        # CRITICAL FIX: Initialize the worker's message history with the proper system prompt
        # This ensures the worker has context when it starts its first cycle
        if not worker_agent.message_history:  # Only if history is empty
            initial_system_prompt = self.workflow_manager.get_system_prompt(worker_agent, self)
            worker_agent.message_history.append({
                "role": "system", 
                "content": initial_system_prompt
            })
            logger.info(f"AgentManager: Initialized worker '{worker_agent_id}' with system prompt containing injected task context.")
        else:
            logger.debug(f"AgentManager: Worker '{worker_agent_id}' already has message history. Injecting framework directive to wake from prior state.")
            
            # Condense the history for the worker to avoid blowing up context window
            # Retain system prompt (index 0). Retain last 2-4 messages. Condense the rest.
            if len(worker_agent.message_history) > 6:
                # Keep system prompt
                sys_prompt = worker_agent.message_history[0]
                
                # We can inject a summary message
                # Round 3y: the note says what really happened - the earlier history is gone (it used to say "You retain
                # your knowledge", 2026-10-27: workers then wrote tests from memory of code they no longer had)
                summary_msg = {
                    "role": "system",
                    "content": ("[Framework System Reminder]: The history of your earlier tasks was removed to save memory - "
                                "you do NOT remember the code you or others wrote. Everything that was saved is in the "
                                "files: the CODE MAP shows the interface of your new task's files, and file_system 'read' "
                                "shows a file in full. Read a file before you change it or write tests for it.")
                }
                
                # Keep the last 4 messages to preserve immediate recent context (likely the transition to worker_wait)
                recent_msgs = worker_agent.message_history[-4:]
                
                worker_agent.message_history = [sys_prompt, summary_msg] + recent_msgs
                logger.info(f"AgentManager: Condensed history for worker '{worker_agent_id}' down to {len(worker_agent.message_history)} messages.")

        # Wake up the worker with a system directive and workspace context so it knows what exists
        if task_progress_from_tool in ["finished", "completed"]:
            immediate_directive = f"[Framework Directive]: The PM has marked your task '{task_description_from_tool}' as FINISHED. Please acknowledge this and transition your state to 'worker_report' or 'worker_wait' as appropriate.{workspace_listing}"
        elif target_state == WORKER_STATE_WORK:
            immediate_directive = (
                f"[Framework Directive]: Continue your task (task_id: {task_id_from_tool}), which you already started "
                f"(progress: '{resumed_progress}'): {task_description_from_tool}\n"
                f"You are in '{WORKER_STATE_WORK}': there is nothing to decompose. Read the file(s) you need, finish the task, "
                f"run the tests, then request 'worker_test' or 'worker_report'.{workspace_listing}"
            )
        else:
            immediate_directive = f"[Framework Directive]: You have been assigned a new task: {task_description_from_tool}\nThe system prompt has been updated with this goal. You MUST now begin executing it.{workspace_listing}"

        worker_agent.message_history.append({
            "role": "user",
            "content": immediate_directive
        })

        # Log this activation and context injection to DB for traceability
        if self.current_session_db_id:
            await self.db_manager.log_interaction(
                session_id=self.current_session_db_id,
                agent_id=worker_agent_id,
                role="system_framework_event",
                content=f"Worker activated for task {task_id_from_tool}. Injected task description: {task_description_from_tool}"
            )

        await self.schedule_cycle(worker_agent, retry_count=0)
        logger.info(f"AgentManager: Worker '{worker_agent_id}' scheduled for task '{task_id_from_tool}' with proper context.")
        return "activated"

    async def _check_pm_completion_status(self, agent: Agent) -> bool:
        """
        Check if a PM agent's project appears to be complete by examining task status
        and worker activity. Returns True if project appears complete.
        """
        try:
            # Use the project_management tool to check task status
            if not self.tool_executor or 'project_management' not in self.tool_executor.tools:
                logger.warning(f"PM completion check: project_management tool not available for agent '{agent.agent_id}'")
                return False
                
            # Get the current project name from the agent's config
            project_name = agent.agent_config.get("config", {}).get("project_name_context", "Unknown Project")
            
            # Call the project_management tool indirectly without agent state changes
            raw_result = await self.tool_executor.execute_tool(
                agent_id=agent.agent_id,
                agent_sandbox_path=agent.sandbox_path,
                tool_name="project_management", 
                tool_args={"action": "list_tasks"},
                project_name=self.current_project,
                session_name=self.current_session,
                manager=self
            )
            
            if not raw_result or (isinstance(raw_result, dict) and raw_result.get("status") != "success"):
                logger.debug(f"PM completion check: Failed to get task list for agent '{agent.agent_id}'")
                return False
                
            # Parse the result content
            import json
            if isinstance(raw_result, str):
                try:
                    task_data = json.loads(raw_result)
                except json.JSONDecodeError:
                    logger.debug(f"PM completion check: Failed to parse task data for agent '{agent.agent_id}'")
                    return False
            elif isinstance(raw_result, dict):
                # execute_tool typically returns the dictionary structure directly for project_management
                task_data = raw_result
            else:
                return False
                
            tasks = task_data.get("tasks", [])
            if not tasks:
                return False
                
            # A project is incomplete if any task is still in progress, todo, waiting, or stuck
            incomplete_tasks = [
                task for task in tasks
                if task.get("task_progress") not in ["finished", "completed", "decomposed", "deleted"]
            ]
            
            if incomplete_tasks:
                logger.debug(f"PM completion check: Found {len(incomplete_tasks)} incomplete tasks for agent '{agent.agent_id}'. Project NOT complete.")
                return False
                
            # If all current tasks are finished, the PM must also have entered audit or standby
            if agent.state not in [PM_STATE_AUDIT, PM_STATE_STANDBY]:
                logger.debug(f"PM completion check: All tasks finished, but PM '{agent.agent_id}' is still in state '{agent.state}'. Project NOT complete yet.")
                return False

            team_id = self.state_manager.get_agent_team(agent.agent_id)
            if team_id:
                team_agents = self.state_manager.get_agents_in_team(team_id)
                active_workers = [a for a in team_agents if a.agent_type == AGENT_TYPE_WORKER and a.status != AGENT_STATUS_IDLE]
                if active_workers:
                    return False

            logger.info(f"PM completion check: All tasks finished and PM '{agent.agent_id}' in '{agent.state}'. Project complete.")
            return True
                
        except Exception as e:
            logger.error(f"PM completion check: Error checking completion status for agent '{agent.agent_id}': {e}", exc_info=True)
            return False


logging.info("manager.py: Module loading finished.")

# Resolve forward references for CycleContext
CycleContext.update_refs(AgentManager=AgentManager, Agent=Agent)
