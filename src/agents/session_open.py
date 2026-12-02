# START OF FILE src/agents/session_open.py
"""
Round 6b: the Admin AI opens a saved project session (system_help actions 'list_sessions' and 'open_session').

2026-12-02 10:19-10:25: after a restart of TrippleEffect the open session was the new, empty 'DefaultProject/startup_1796177655'.
The user asked the Admin AI to start the game finished in the run before (Laptop_Snake_Multiplayer/startup_1796172721).
admin_ai found its files with file_system scope 'projects', but could not run it: command_executor has only the scopes
'private' (its sandbox) and 'shared' (the workspace of the OPEN session - empty), and the 'projects_base/...' paths that
tool results show are no real paths. 54 tool calls later it gave up. Only the UI's "Load Session" could switch the session.

open_session() does what that button does, from the Admin AI's turn: it loads the saved agents, teams and histories of the
session (session_manager.load_session) - the Admin AI keeps its own history and state, and the user's chat is not
cleared - and makes it the current session, so its workspace is the 'shared' scope of file_system and command_executor,
its task list is the one project_management shows, and its PM can take an update. A session without a saved agents file
is opened without agents. Refused while an agent of the open session is in the middle of a turn, and while a project plan
waits for the user's approval. The open session is saved first when it has agents, so it can be opened again.

Never raises: problems come back as {"status": "error", "message": ...}.
"""
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

SESSION_FILE = "agent_session_data.json"
MAX_LISTED_SESSIONS = 15
MAX_SHOWN_FILES = 25
_BUSY_STATUSES = ("processing", "executing_tool", "awaiting_tool_result", "planning")


def _norm(name: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name or "").strip().lower()).strip("_")


def _project_dirs(projects_base: Path) -> List[Path]:
    try:
        return sorted(p for p in Path(projects_base).iterdir() if p.is_dir() and not p.name.startswith("."))
    except OSError:
        return []


def find_project_dir(projects_base: Path, name: Any) -> Optional[Path]:
    """The project folder named `name`: exactly, else the one whose name matches ignoring case, spaces and punctuation."""
    text = str(name or "").strip().strip("/")
    if not text:
        return None
    exact = Path(projects_base) / text
    if exact.is_dir() and exact.parent == Path(projects_base):
        return exact
    wanted = _norm(text)
    matches = [p for p in _project_dirs(projects_base) if _norm(p.name) == wanted]
    return matches[0] if len(matches) == 1 else None


def _sessions(projects_base: Path, project: str) -> List[Dict[str, Any]]:
    """The sessions of a project, oldest first: name, files, work_files, last_changed (project_folders' view)."""
    from src.utils.project_folders import existing_project_info
    info = existing_project_info(Path(projects_base), project, None) or {}
    return list(info.get("sessions") or [])


def _default_session(projects_base: Path, project: str) -> Optional[str]:
    """The latest session with work files, else the latest one."""
    from src.utils.project_folders import existing_project_info
    info = existing_project_info(Path(projects_base), project, None) or {}
    return info.get("carry_session") or info.get("latest_session")


def split_project_session(project: Any, session: Any) -> Tuple[str, str]:
    """'Project/session' (or a path with 'shared_workspace' after it) in `project` names both."""
    project_text = str(project or "").strip().strip("/")
    session_text = str(session or "").strip().strip("/")
    parts = [p for p in project_text.split("/") if p]
    if "projects_base" in parts:
        parts = parts[parts.index("projects_base") + 1:]
    if len(parts) >= 2:
        project_text = parts[0]
        if not session_text:
            session_text = parts[1]
    elif parts:
        project_text = parts[0]
    return project_text, session_text


def list_sessions_text(manager: Any, projects_base: Path) -> str:
    """The saved project sessions, latest first, with the open one marked."""
    rows = []
    for project_dir in _project_dirs(projects_base):
        for session in _sessions(projects_base, project_dir.name):
            rows.append((session.get("last_changed") or "", project_dir.name, session))
    if not rows:
        return "There are no saved project sessions."
    rows.sort(key=lambda row: row[0], reverse=True)
    current = (getattr(manager, "current_project", None), getattr(manager, "current_session", None))
    lines = [f"Saved project sessions (latest first, {min(len(rows), MAX_LISTED_SESSIONS)} of {len(rows)}):"]
    for changed, project, session in rows[:MAX_LISTED_SESSIONS]:
        name = session.get("name")
        saved = (Path(projects_base) / project / str(name) / SESSION_FILE).is_file()
        mark = " <- open now" if (project, name) == current else ""
        lines.append(f"- project '{project}', session '{name}': {session.get('work_files', 0)} work file(s), last changed "
                     f"{changed or '?'}{'' if saved else ', no saved agents'}{mark}")
    lines.append("Open one with system_help action 'open_session' (project, session); its workspace then is your 'shared' scope.")
    return "\n".join(lines)


def _dynamic_agents(manager: Any) -> List[Any]:
    boot = set(getattr(manager, "bootstrap_agents", None) or [])
    return [a for aid, a in (getattr(manager, "agents", None) or {}).items() if aid not in boot]


def _workspace_listing(workspace: Path) -> str:
    from src.utils.project_folders import work_files
    files = work_files(workspace)
    if not files:
        return "Its workspace has no work files."
    shown = ", ".join(files[:MAX_SHOWN_FILES])
    more = f" and {len(files) - MAX_SHOWN_FILES} more" if len(files) > MAX_SHOWN_FILES else ""
    return f"Its work files ({len(files)}): {shown}{more}."


async def _drop_dynamic_agents(manager: Any) -> None:
    """For a session without a saved agents file: the agents of the session that was open do not belong to it."""
    from src.agents import agent_lifecycle
    for agent in _dynamic_agents(manager):
        ok, message = await agent_lifecycle.delete_agent_instance(manager, agent.agent_id)
        if not ok:
            logger.warning(f"session_open: could not remove '{agent.agent_id}': {message}")
    state_manager = getattr(manager, "state_manager", None)
    if state_manager is not None and hasattr(state_manager, "clear_state"):
        state_manager.clear_state()


async def open_session(manager: Any, project: Any, session: Any = None, opener_id: Optional[str] = None) -> Dict[str, Any]:
    """Opens a saved session of a project for the Admin AI (`opener_id` keeps its history). See the module docstring."""
    try:
        from src.config.settings import settings
        projects_base = Path(settings.PROJECTS_BASE_DIR)
        project_text, session_text = split_project_session(project, session)
        if not project_text:
            return {"status": "error", "message": "'project' is required for 'open_session'. " + list_sessions_text(manager, projects_base)}
        project_dir = find_project_dir(projects_base, project_text)
        if project_dir is None:
            return {"status": "error", "message": f"There is no project '{project_text}'. " + list_sessions_text(manager, projects_base)}
        project_name = project_dir.name
        session_name = session_text or _default_session(projects_base, project_name)
        if not session_name or not (project_dir / session_name).is_dir():
            names = ", ".join(f"'{s.get('name')}'" for s in _sessions(projects_base, project_name)) or "none"
            return {"status": "error", "message": f"Project '{project_name}' has no session '{session_text or '?'}'. Its sessions: {names}."}
        workspace = project_dir / session_name / "shared_workspace"
        current = (getattr(manager, "current_project", None), getattr(manager, "current_session", None))
        if current == (project_name, session_name):
            return {"status": "success", "message": f"Project '{project_name}', session '{session_name}' is already open: its "
                    "workspace is your 'shared' scope. " + _workspace_listing(workspace)}

        busy = [a.agent_id for a in _dynamic_agents(manager) if str(getattr(a, "status", "")) in _BUSY_STATUSES]
        if busy:
            return {"status": "error", "message": f"Not opened: agents of the open project '{current[0]}' are working "
                    f"({', '.join(busy)}). Opening another session removes them; wait until they are idle, or ask the user."}
        pending = getattr(manager, "pending_approval_pms", None)
        waiting = pending() if callable(pending) else []
        if waiting:
            return {"status": "error", "message": "Not opened: a project plan waits for the user's approval "
                    f"({', '.join(a.agent_id for a in waiting)}). The user approves or rejects it first."}

        if _dynamic_agents(manager) and current[0] and current[1]:
            saved, save_message = await manager.session_manager.save_session(current[0], current[1])
            if not saved:
                return {"status": "error", "message": f"Not opened: the open session '{current[0]}/{current[1]}' could not be saved first ({save_message})."}

        keep = [opener_id] if opener_id else []
        if (project_dir / session_name / SESSION_FILE).is_file():
            ok, load_message = await manager.load_session(project_name, session_name, preserve_agent_ids=keep, keep_chat=True)
            if not ok:
                return {"status": "error", "message": f"Opening '{project_name}/{session_name}' failed: {load_message}"}
        else:
            await _drop_dynamic_agents(manager)
            await manager.set_project_session_context(project_name, session_name, loading=True)
            load_message = "It has no saved agents."
            send = getattr(manager, "send_to_ui", None)
            if send is not None:
                await send({"type": "system_event", "event": "session_loaded", "project": project_name, "session": session_name,
                            "message": load_message, "keep_chat": True})

        agents = [f"{a.agent_id} ({getattr(a, 'agent_type', '?')})" for a in _dynamic_agents(manager)]
        team_text = f" Its agents are back and idle: {', '.join(agents)}." if agents else ""
        logger.info(f"session_open: opened '{project_name}/{session_name}' (was '{current[0]}/{current[1]}').")
        return {"status": "success", "message": (
            f"Opened project '{project_name}', session '{session_name}'. Its workspace is now your 'shared' scope: file_system "
            "and command_executor with scope 'shared' work in it, with paths relative to it (e.g. 'README.md', not "
            f"'projects_base/...').{team_text} " + _workspace_listing(workspace))}
    except Exception as err:
        logger.error(f"session_open: opening '{project}/{session}' failed: {err}", exc_info=True)
        return {"status": "error", "message": f"Opening the session failed: {err}"}
