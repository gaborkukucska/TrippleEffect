# START OF FILE src/tools/system_help.py
import asyncio
import datetime
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from src.tools.base import BaseTool, ToolParameter
from src.config.settings import BASE_DIR

if TYPE_CHECKING:
    from src.agents.manager import AgentManager

logger = logging.getLogger(__name__)

LOGS_DIRECTORY = Path(os.getenv("TE_LOG_DIR") or BASE_DIR / "logs")  # Round 6i: the same folder as src/main.py

SYSTEM_HELP_ACTIONS = ("get_time", "search_logs", "list_sessions", "open_session", "ask_user_about_stuck_task")


class SystemHelpTool(BaseTool):
    name: str = "system_help"
    auth_level: str = "admin"
    # Round 6b: + 'list_sessions' / 'open_session' - a saved project session becomes the open one (src/agents/session_open.py)
    summary: Optional[str] = "Provides system time, searches logs, lists and opens saved project sessions. (Admin only)"
    description: str = (
        "Provides system-level information. Actions: 'get_time', 'search_logs', 'list_sessions' (the saved project sessions), "
        "'open_session' (opens a saved session of a project - e.g. one finished before a restart: its workspace becomes your "
        "'shared' scope, so you can read, run and test it there; its PM and team are back), 'ask_user_about_stuck_task' "
        "(a stuck task you were told about goes to the user as a decision card; all agents pause until they answer).")
    parameters: List[ToolParameter] = [
        ToolParameter(name="action", type="string", description="The operation: 'get_time', 'search_logs', 'list_sessions', 'open_session' or 'ask_user_about_stuck_task'.", required=True),
        ToolParameter(name="log_query", type="string", description="Text to search for in logs.", required=False),
        ToolParameter(name="max_log_lines", type="integer", description="Max log lines to return (default 20).", required=False),
        ToolParameter(name="agent_id_filter", type="string", description="Filter logs by agent ID.", required=False),
        ToolParameter(name="project", type="string", description="open_session: the project's name (its folder).", required=False),
        ToolParameter(name="session", type="string", description="open_session: the session's name (default: its latest session with work files).", required=False),
        ToolParameter(name="task_id", type="string", description="ask_user_about_stuck_task: the stuck task's id from the escalation message.", required=False),
        ToolParameter(name="reason", type="string", description="ask_user_about_stuck_task: what you need the user to decide (one sentence).", required=False),
    ]

    async def execute(self, agent_id: str, manager: 'AgentManager', **kwargs: Any) -> Dict[str, Any]: # type: ignore[reportIncompatibleMethodOverride]
        action = kwargs.get("action")
        if not action or action not in SYSTEM_HELP_ACTIONS:
            return {"status": "error", "message": f"Invalid action. Must be one of: {', '.join(SYSTEM_HELP_ACTIONS)}."}

        try:
            if action == "get_time":
                now_utc = datetime.datetime.now(datetime.timezone.utc)
                formatted_time = now_utc.isoformat(sep=' ', timespec='seconds')
                return {"status": "success", "time": formatted_time}

            elif action == "list_sessions":  # Round 6b
                from src.agents.session_open import list_sessions_text
                from src.config.settings import settings
                return {"status": "success", "message": list_sessions_text(manager, settings.PROJECTS_BASE_DIR)}

            elif action == "open_session":  # Round 6b
                from src.agents.session_open import open_session
                return await open_session(manager, kwargs.get("project"), kwargs.get("session"), opener_id=agent_id)

            elif action == "ask_user_about_stuck_task":  # Round 6h
                from src.agents.task_escalation import ask_user
                ok, text = await ask_user(manager, kwargs.get("task_id"), kwargs.get("reason"))
                return {"status": "success" if ok else "error", "message": text}

            elif action == "search_logs":
                log_query = kwargs.get("log_query")
                if not log_query:
                    return {"status": "error", "message": "'log_query' is required for 'search_logs'."}

                max_lines = int(kwargs.get("max_log_lines", 20))
                agent_filter = kwargs.get("agent_id_filter")

                search_result = await self._search_logs_safe(log_query, max_lines, agent_filter)

                if isinstance(search_result, str): # Error case
                    return {"status": "error", "message": search_result}

                return {"status": "success", "message": f"Found {len(search_result)} log line(s).", "logs": search_result}

        except Exception as e:
            logger.error(f"Error in SystemHelpTool action '{action}': {e}", exc_info=True)
            return {"status": "error", "message": f"Unexpected error: {e}"}

    async def _search_logs_safe(self, query: str, max_lines: int, agent_filter: Optional[str]) -> List[str] | str:
        if not LOGS_DIRECTORY.is_dir():
            return "Error: Log directory not found."

        try:
            log_files = list(LOGS_DIRECTORY.glob("*.log"))
            if not log_files:
                return "Error: No log files found."

            latest_log_file = max(log_files, key=lambda p: p.stat().st_mtime)

            matching_lines = []
            query_lower = query.lower()
            agent_filter_regex = re.compile(re.escape(agent_filter)) if agent_filter else None

            def read_and_filter():
                lines = []
                with open(latest_log_file, 'r', encoding='utf-8', errors='ignore') as f:
                    for line in reversed(list(f)):
                        if len(lines) >= max_lines: break
                        if agent_filter_regex and not agent_filter_regex.search(line): continue
                        if query_lower in line.lower():
                            lines.append(line.strip())
                return lines

            result = await asyncio.to_thread(read_and_filter)
            return result[::-1]
        except Exception as e:
            return f"Error searching logs: {e}"

    def get_detailed_usage(self, agent_context: Optional[Dict[str, Any]] = None, sub_action: Optional[str] = None) -> str:
        """
        Returns detailed usage information for the system_help tool.
        """
        common_header = (
            "**Tool Name:** system_help\n\n"
            "**Description:**\n"
            "Provides system-level information. This tool is essential for understanding the current operational context and for debugging issues by searching logs.\n"
        )

        action_details: Dict[str, str] = {
            "get_time": (
                "\n**Action: get_time**\n"
                "Retrieves the current time in UTC.\n\n"
                "**Parameters:** None\n\n"
                "**Example JSON:**\n"
                "```json\n"
                "{\n"
                "  \"action\": \"get_time\"\n"
                "}\n"
                "```\n"
            ),
            "search_logs": (
                "\n**Action: search_logs**\n"
                "Searches the latest log file for specific information.\n\n"
                "**Parameters:**\n"
                "* `log_query` (string, required): The text or pattern to search for in the logs.\n"
                "* `max_log_lines` (integer, optional): The maximum number of matching log lines to return. Defaults to 20.\n"
                "* `agent_id_filter` (string, optional): Filters the log search to only include lines related to a specific agent ID.\n\n"
                "**Example JSON:**\n"
                "```json\n"
                "{\n"
                "  \"action\": \"search_logs\",\n"
                "  \"log_query\": \"error\",\n"
                "  \"agent_id_filter\": \"admin_ai\"\n"
                "}\n"
                "```\n"
            ),
            "list_sessions": (
                "\n**Action: list_sessions**\n"
                "Lists the saved project sessions (latest first) with their number of work files; the open one is marked.\n\n"
                "**Parameters:** None\n"
            ),
            "ask_user_about_stuck_task": (
                "\n**Action: ask_user_about_stuck_task**\n"
                "For a worker's task the framework told you is STUCK: the user gets a decision card (tell you what to do, "
                "keep going, or stop the worker) and ALL agents pause until they answer. Use it instead of asking the user "
                "in a text reply, which shows no card and pauses nothing. Their answer comes to you as a message.\n\n"
                "**Parameters:**\n"
                "* `task_id` (string): the stuck task's id from the escalation message (optional when only one is stuck).\n"
                "* `reason` (string, optional): what the user has to decide, in one sentence.\n"
            ),
            "open_session": (
                "\n**Action: open_session**\n"
                "Opens a saved session of a project, like the UI's Load Session: its workspace becomes your 'shared' scope "
                "(file_system and command_executor, paths relative to it), its task list the one project_management shows, and "
                "its PM and team are back (idle). Your own conversation stays as it is. Refused while agents of the open project "
                "are working or a project plan waits for approval.\n\n"
                "**Parameters:**\n"
                "* `project` (string, required): the project's name, as list_sessions shows it.\n"
                "* `session` (string, optional): the session's name; default: the project's latest session with work files.\n\n"
                "**Example JSON:**\n"
                "```json\n"
                "{\n"
                "  \"action\": \"open_session\",\n"
                "  \"project\": \"My_Project\"\n"
                "}\n"
                "```\n"
            ),
        }

        if sub_action and sub_action in action_details:
            return common_header + action_details[sub_action]

        full_usage = common_header + "".join(action_details.values())
        return full_usage.strip()
