# START OF FILE tests/unit/test_round6f.py
"""
Round 6f (run of 2026-12-02 18:17-19:12 on Round 6e, WiFi_Snake_Game, Flask + Socket.IO):

* "[Needs your decision] W1 is STUCK on task ..." (19:08:49, W2 at 19:12:11) came as plain red text in the main chat and
  nothing paused: W3 was refused for the same problem six more times. The user: it should show like the Guardian's cards
  and pause the system. Now the stuck-task ladder's user rung is a decision card (tell the Admin AI / keep going / stop
  the worker) and the whole system waits for it (CGEscalation.start_stuck_review, AgentManager.resolve_stuck_task); a
  message typed in the chat while it waits is the decision "tell the Admin AI";
* why the three workers were stuck: server/server.py had `@app.route('/')` with `send_from_directory('public',
  'index.html')`. Flask takes that relative folder from the app module's folder - server/public/, which does not exist -
  so GET / answered 404 for half an hour, and the refusal said only "answers 404 instead of the page".
"""
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.agents.cg_escalation import CGEscalation, STUCK_ACTIONS
from src.agents.constants import (AGENT_STATUS_ERROR, AGENT_STATUS_IDLE, AGENT_TYPE_ADMIN, AGENT_TYPE_PM,
                                  AGENT_TYPE_WORKER, BOOTSTRAP_AGENT_ID)

TASK = "0456636d-7790-4f66-afcf-bc65142bc7a5"
DESCRIPTION = "Kick-off Task 3: Build server with Flask and WebSocket"
LAST_ERROR = ("Task '0456636d' was NOT marked finished: it makes `server/server.py`, the file that starts the program, and "
              "the server runs, but http://localhost:5000/ answers 404")


def run(coro):
    return asyncio.run(coro)


def _agent(agent_id, agent_type, status=AGENT_STATUS_IDLE):
    agent = SimpleNamespace(agent_id=agent_id, agent_type=agent_type, status=status, state="work", message_history=[],
                            _injected_task_description=DESCRIPTION)
    agent.set_status = lambda value, **kwargs: setattr(agent, "status", value)
    return agent


def _manager():
    from src.agents.manager import AgentManager
    manager = object.__new__(AgentManager)
    admin, pm = _agent(BOOTSTRAP_AGENT_ID, AGENT_TYPE_ADMIN), _agent("PM1", AGENT_TYPE_PM)
    w1, w3 = _agent("W1", AGENT_TYPE_WORKER), _agent("W3", AGENT_TYPE_WORKER)
    manager.agents = {a.agent_id: a for a in (admin, pm, w1, w3)}
    manager.current_project, manager.current_session, manager.current_session_db_id = "WiFi_Snake_Game", "s1", None
    manager.ui = []
    manager.started = []

    async def send_to_ui(payload):
        manager.ui.append(payload)

    async def schedule_cycle(agent, retry_count=0):   # what AgentManager.schedule_cycle does with a pause
        reason = manager.cg_escalation.cycle_block_reason(agent)
        if reason:
            manager.cg_escalation.defer(agent, retry_count)
            return None
        manager.started.append(agent.agent_id)
    manager.send_to_ui = send_to_ui
    manager.schedule_cycle = schedule_cycle
    manager.push_agent_status_update = AsyncMock()
    manager.set_project_session_context = AsyncMock()
    manager.interaction_handler = SimpleNamespace(route_and_activate_agent_message=AsyncMock(
        return_value=({"status": "delivered"}, None)))
    manager.state_manager = SimpleNamespace(get_agent_team=lambda agent_id: "team_1",
                                            get_agents_in_team=lambda team_id: [pm, w1, w3])
    manager.cg_escalation = CGEscalation(manager)
    return manager


def _card(manager):
    return [m for m in manager.ui if m.get("type") == "stuck_task_decision"]


def _stuck_to_user(manager, worker="W1", task=TASK):
    from src.agents.task_escalation import escalate
    return run(escalate(manager, manager.agents[worker], task, 8, "user", LAST_ERROR))


# ============================================================================================ the card, and the pause
def test_the_users_rung_shows_a_card_and_pauses_the_system():
    manager = _manager()
    assert _stuck_to_user(manager) == "user"
    cards = _card(manager)
    assert len(cards) == 1 and cards[0]["agent_id"] == "W1" and cards[0]["system_paused"] is True
    assert cards[0]["task_id"] == TASK and DESCRIPTION in cards[0]["description"]
    assert cards[0]["content"].startswith("[Needs your decision] W1 is STUCK") and "All agents are PAUSED" in cards[0]["content"]
    assert not any(m.get("type") == "framework_notice" for m in manager.ui)        # no plain text notice any more
    assert any("PAUSED" in str(m.get("content")) for m in manager.ui if m.get("type") == "system_event")
    escalation = manager.cg_escalation
    assert escalation.is_system_paused()
    for agent_id in ("W3", "PM1", BOOTSTRAP_AGENT_ID):                             # nobody starts a cycle
        assert "stuck task" in escalation.cycle_block_reason(manager.agents[agent_id])
        run(manager.schedule_cycle(manager.agents[agent_id]))
    assert manager.started == []
    assert run(escalation.check_timeouts()) == []                                   # concerns do not climb meanwhile


def test_a_task_waiting_for_the_user_gets_no_second_card():
    manager = _manager()
    _stuck_to_user(manager)
    _stuck_to_user(manager)
    assert len(_card(manager)) == 1 and len(manager.cg_escalation.pending_stuck()) == 1
    _stuck_to_user(manager, worker="W3", task="de4e5202")                           # another task: its own card
    assert len(_card(manager)) == 2 and len(manager.cg_escalation.pending_stuck()) == 2


def test_without_the_escalation_it_is_the_old_notice():
    from src.agents.task_escalation import escalate
    sent = []

    async def send_to_ui(payload):
        sent.append(payload)
    manager = SimpleNamespace(agents={}, send_to_ui=send_to_ui, interaction_handler=None, state_manager=None)
    assert run(escalate(manager, _agent("W1", AGENT_TYPE_WORKER), TASK, 8, "user", LAST_ERROR)) == "user"
    assert sent and sent[0]["type"] == "framework_notice"


# ============================================================================================ the user's answers
def _paused_with_deferred():
    manager = _manager()
    _stuck_to_user(manager)
    run(manager.schedule_cycle(manager.agents["W3"]))
    run(manager.schedule_cycle(manager.agents["PM1"]))
    return manager, manager.cg_escalation.pending_stuck()[0]


def test_keep_going_resumes_the_agents():
    manager, decision = _paused_with_deferred()
    ok, text = run(manager.resolve_stuck_task(decision.decision_id, "keep_going"))
    assert ok and "keeps going" in text and decision.status == "resolved" and decision.action == "keep_going"
    assert not manager.cg_escalation.is_system_paused()
    assert sorted(manager.started) == ["PM1", "W3"]                                  # the cycles that waited
    assert manager.ui[-1]["content"] == "Agents RESUMED."
    assert "KEEP GOING" in manager.agents[BOOTSTRAP_AGENT_ID].message_history[-1]["content"]
    ok, text = run(manager.resolve_stuck_task(decision.decision_id, "keep_going"))  # a second click
    assert not ok and "no pending" in text


def test_stop_stops_the_worker_and_tells_its_pm():
    manager, decision = _paused_with_deferred()
    ok, _ = run(manager.resolve_stuck_task(decision.decision_id, "stop_worker"))
    w1 = manager.agents["W1"]
    assert ok and w1.status == AGENT_STATUS_ERROR and w1._stopped_by_user is True
    call = manager.interaction_handler.route_and_activate_agent_message.await_args.kwargs
    assert call["target_identifier"] == "PM1" and "the USER STOPPED W1" in call["message_content"]
    assert "give it to another worker" in call["message_content"]
    assert not manager.cg_escalation.is_system_paused() and sorted(manager.started) == ["PM1", "W3"]


def test_tell_the_admin_ai_gives_it_the_users_answer_before_it_runs():
    manager, decision = _paused_with_deferred()
    admin = manager.agents[BOOTSTRAP_AGENT_ID]
    ok, _ = run(manager.resolve_stuck_task(decision.decision_id, "tell_admin",
                                           "Make Flask send public/ from the project root, then go on"))
    assert ok and decision.action == "tell_admin"
    note, typed = admin.message_history[-2], admin.message_history[-1]
    assert note["role"] == "system" and "answers the stuck-task notice" in note["content"] and "W1 is STUCK" in note["content"]
    assert typed["role"] == "user" and typed["content"] == "Make Flask send public/ from the project root, then go on"
    assert typed.get("from_user") is True                                            # a typed message: it gets answered
    assert BOOTSTRAP_AGENT_ID in manager.started and not manager.cg_escalation.is_system_paused()


def test_a_message_typed_while_it_waits_is_the_decision():
    manager = _manager()
    _stuck_to_user(manager)
    _stuck_to_user(manager, worker="W3", task="de4e5202")
    run(manager.handle_user_message("Drop the database task, the game does not need it"))
    escalation = manager.cg_escalation
    assert escalation.pending_stuck() == [] and not escalation.is_system_paused()
    history = manager.agents[BOOTSTRAP_AGENT_ID].message_history
    assert "W1 is STUCK" in history[-2]["content"] and "W3 is STUCK" in history[-2]["content"]
    assert history[-1]["content"] == "Drop the database task, the game does not need it"
    assert manager.started.count(BOOTSTRAP_AGENT_ID) == 1


def test_a_concern_and_a_stuck_task_both_hold_the_pause():
    manager, decision = _paused_with_deferred()
    escalation = manager.cg_escalation
    escalation._paused_for = "cg_1"                     # a Guardian concern the user also decides, settled first
    run(escalation.resume())
    assert escalation.is_system_paused() and manager.started == []
    run(manager.resolve_stuck_task(decision.decision_id, "keep_going"))
    assert not escalation.is_system_paused() and sorted(manager.started) == ["PM1", "W3"]


def test_unknown_answers_change_nothing():
    manager, decision = _paused_with_deferred()
    assert run(manager.resolve_stuck_task(decision.decision_id, "approve")) == (
        False, f"Unknown answer 'approve' (one of: {', '.join(STUCK_ACTIONS)}).")
    assert run(manager.resolve_stuck_task("stuck_99", "keep_going"))[0] is False
    assert manager.cg_escalation.is_system_paused() and decision.status == "pending"


def test_the_ui_and_the_websocket_know_the_card():
    handlers = Path("static/js/handlers.js").read_text(encoding="utf-8")
    assert "case 'stuck_task_decision':" in handlers and 'type: "stuck_task_response"' in handlers
    for action in STUCK_ACTIONS:
        assert f'action: "{action}"' in handlers
    socket = Path("src/api/websocket_manager.py").read_text(encoding="utf-8")
    assert 'message_type == "stuck_task_response"' in socket and "resolve_stuck_task(" in socket


# ============================================================================================ Flask's relative folders
SERVER = ("import os\nfrom flask import Flask, send_from_directory\nfrom flask_socketio import SocketIO\n\n"
          "app = Flask(__name__)\nsocketio = SocketIO(app)\n\n\n@app.route('/')\ndef index():\n"
          "    from flask import send_from_directory\n    return send_from_directory('public', 'index.html')\n")


def _project(tmp_path, server=SERVER, entry="server/server.py"):
    (tmp_path / entry).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / entry).write_text(server, encoding="utf-8")
    (tmp_path / "public").mkdir(exist_ok=True)
    (tmp_path / "public" / "index.html").write_text("<html></html>", encoding="utf-8")
    return tmp_path


def test_the_404_names_flasks_folder(tmp_path):
    from src.utils.program_run_check import _page_problem, flask_folder_cause
    root = _project(tmp_path)
    cause = flask_folder_cause(root, "server/server.py")
    assert cause.startswith(" `send_from_directory('public', ...)` in server/server.py (line 12) looks in server/public/")
    assert "Flask takes a relative folder from the folder of the app's module" in cause
    assert "os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'public')" in cause
    problem = _page_problem((404, "text/html; charset=utf-8", "<!doctype html> <title>404 Not Found</title>"), 5000,
                            ["public/index.html"], root=root, entry="server/server.py")
    assert problem.startswith("the server runs, but http://localhost:5000/ answers 404") and cause in problem
    assert "Make the server send the page for GET /" not in problem
    other = _page_problem((500, "text/html", "boom"), 5000, ["public/index.html"], root=root, entry="server/server.py")
    assert "Flask takes" not in other and "Make the server send the page for GET /" in other


def test_only_a_folder_flask_cannot_find_is_named(tmp_path):
    from src.utils.program_run_check import flask_folder_cause
    root = _project(tmp_path)
    (root / "server" / "public").mkdir()
    assert flask_folder_cause(root, "server/server.py") == ""                       # it is where Flask looks
    assert flask_folder_cause(_project(tmp_path / "top", entry="app.py"), "app.py") == ""   # app at the root
    absolute = SERVER.replace("send_from_directory('public'", "send_from_directory(os.path.join(BASE, 'public')")
    assert flask_folder_cause(_project(tmp_path / "abs", absolute), "server/server.py") == ""
    assert flask_folder_cause(_project(tmp_path / "py", "import http.server\nsend_from_directory('public')\n"),
                              "server/server.py") == ""                            # no Flask app
    static = "from flask import Flask\napp = Flask(__name__, static_folder='public', static_url_path='')\n"
    cause = flask_folder_cause(_project(tmp_path / "static", static), "server/server.py")
    assert cause.startswith(" `static_folder='public'` in server/server.py (line 2) looks in server/public/")
    assert flask_folder_cause(_project(tmp_path / "js", "app.use(express.static('public'))"), "server/server.js") == ""


def test_the_assets_problem_names_it_too(tmp_path):
    from src.utils.program_run_check import page_assets_problem
    root = _project(tmp_path)
    text = page_assets_problem(5000, "public/index.html", [("client.js", "/client.js", 404)], root, "server/server.py")
    assert "looks in server/public/" in text
    assert "looks in server/" not in page_assets_problem(5000, "public/index.html", [("client.js", "/client.js", 500)],
                                                         root, "server/server.py")

# END OF FILE tests/unit/test_round6f.py
