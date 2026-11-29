# START OF FILE tests/unit/test_round5s.py
"""
Round 5s: the run of 2026-11-28 23:20 - 2026-11-29 07:31 (qwen3.5:4b, WiFi_Snake_Multiplayer, Round 5r). The kick-off tasks
1-7 were finished by 23:51; the 7.5 hours after that went to the verify task and its fixes.

1. A server an agent of the PREVIOUS run had started with ' &' (2026-11-28 19:06:50, `node public/server/server.js &`) was
   still running: the framework had shut down at 22:01 without stopping it. It held port 3000 from 23:25 on - the new
   server crashed with EADDRINUSE, `kill 48493` / `fuser -k 3000/tcp` / `pkill -f` were refused (rightly: not the project's
   process), and PM1 made "Create missing server file: public/server/server.js" from the leftover's command line.
2. PM1 moved the fix tasks for W1's src/server/server.js to W4 and W3; each refused finish of such a fix task routed a NEW
   fix task back to W1 (a new verifies: tag each time, so MAX_RUN_FIX_ROUNDS never counted), the title nested deeper.
3. The kick-off note said "run with `node --test tests/*.test.js`" while the planned tests were in sub-folders
   (tests/test_score_logic/score_logic.test.js): W1 put that pattern into package.json, and `npm test` ran NO tests.
"""
import asyncio
import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import types
from contextlib import contextmanager
from pathlib import Path

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order

REPO = Path(__file__).resolve().parents[2]
linux_proc = pytest.mark.skipif(not Path("/proc/self/environ").exists(), reason="needs Linux /proc")


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


def _free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _dead_pid():
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait()
    return child.pid


def _start(env_extra, port=None, cwd=None):
    """A process in its own session (like an agent's ' &' job) with the given environment; listens on `port` if given."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("TE_")}
    env.update(env_extra)
    code = ("import socket,time\ns=socket.socket();s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)\n"
            f"s.bind(('127.0.0.1',{port}));s.listen(1)\ntime.sleep(60)\n") if port else "import time\ntime.sleep(60)\n"
    child = subprocess.Popen([sys.executable, "-c", code], env=env, cwd=cwd, start_new_session=True)
    if port:
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
    else:
        time.sleep(0.2)
    return child


def _gone(child):
    try:
        child.wait(timeout=5)
        return True
    except subprocess.TimeoutExpired:
        return False


def _cleanup(*children):
    for child in children:
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        try:
            child.wait(timeout=2)
        except Exception:
            pass


# ============================================================================================ 1. orphans
def test_which_agent_processes_are_orphans():
    from src.utils.orphans import FRAMEWORK_PID_VAR, FRAMEWORK_STARTED_VAR, framework_identity, is_orphan, start_ticks
    me = framework_identity()
    assert me[FRAMEWORK_PID_VAR] == str(os.getpid()) and me[FRAMEWORK_STARTED_VAR] == start_ticks(os.getpid())
    mine = {"TE_SANDBOX": "1", **me}
    assert not is_orphan(mine, os.getpid(), me)                                    # this framework's own
    assert not is_orphan({"PATH": "/bin"}, os.getpid(), me)                        # not an agent's process at all
    dead = {"TE_SANDBOX": "1", FRAMEWORK_PID_VAR: str(_dead_pid()), FRAMEWORK_STARTED_VAR: "1"}
    assert is_orphan(dead, os.getpid(), me)                                        # its framework run is over
    reused = {"TE_SANDBOX": "1", FRAMEWORK_PID_VAR: "1", FRAMEWORK_STARTED_VAR: "999999999999"}
    assert is_orphan(reused, os.getpid(), me)                                      # pid 1 is another process now
    other_live = {"TE_SANDBOX": "1", FRAMEWORK_PID_VAR: "1", FRAMEWORK_STARTED_VAR: start_ticks(1) or ""}
    assert not is_orphan(other_live, os.getpid(), me)                              # its framework still runs
    legacy = {"TE_SANDBOX": "1"}                                                   # before Round 5s: by start time
    assert is_orphan(legacy, 1, me) and not is_orphan(legacy, os.getpid(), {**me, FRAMEWORK_STARTED_VAR: "1"})


def test_agent_shells_carry_the_frameworks_identity():
    from src.tools.sandbox_runner import build_sandbox_env
    env = build_sandbox_env(home_dir=None, base_env={"PATH": "/bin"})
    assert env["TE_SANDBOX"] == "1" and env["TE_FRAMEWORK_PID"] == str(os.getpid()) and env["TE_FRAMEWORK_STARTED"]


@linux_proc
def test_an_orphan_on_the_port_is_stopped_and_named(tmp_path):
    from src.utils.orphans import find_orphans, free_port_from_orphan, listening_pid
    port = _free_port()
    old_ws = tmp_path / "projects" / "WiFi_Multiplayer_Snake_Game" / "startup_1795851399" / "shared_workspace"
    old_ws.mkdir(parents=True)
    orphan = _start({"TE_SANDBOX": "1", "TE_FRAMEWORK_PID": str(_dead_pid()), "TE_FRAMEWORK_STARTED": "1"}, port, old_ws)
    live = _start({"TE_SANDBOX": "1", "TE_FRAMEWORK_PID": str(os.getpid()),
                   "TE_FRAMEWORK_STARTED": __import__("src.utils.orphans", fromlist=["x"]).start_ticks(os.getpid())})
    stranger = _start({}, _free_port())
    try:
        assert listening_pid(port) == orphan.pid
        found = {o["pid"]: o for o in find_orphans()}
        assert orphan.pid in found and live.pid not in found and stranger.pid not in found
        assert found[orphan.pid]["cwd"] == str(old_ws)
        with quiet():
            said = asyncio.run(free_port_from_orphan(port))
        assert said.startswith(f"port {port} was held by a program an agent had started in an EARLIER run of TrippleEffect "
                               f"(pid {orphan.pid} `")
        assert "(project WiFi_Multiplayer_Snake_Game)" in said and said.endswith("the port is free now")
        assert _gone(orphan) and live.poll() is None and stranger.poll() is None
        # a port held by a live framework's process or another program is never freed
        with quiet():
            assert asyncio.run(free_port_from_orphan(listening_pid(port))) is None
    finally:
        _cleanup(orphan, live, stranger)


@linux_proc
def test_the_framework_stops_what_its_agents_left_running(tmp_path):
    from src.tools import sandbox_runner
    with quiet():
        result = asyncio.run(sandbox_runner.run_sandboxed("sleep 60 &", tmp_path, 10, agent_id="W2"))
    assert result.status == "completed" and result.pid
    assert result.pid in sandbox_runner._STARTED_GROUPS and sandbox_runner.group_alive(result.pid)
    with quiet():
        stopped = asyncio.run(sandbox_runner.stop_started_groups("test"))
    assert stopped >= 1
    for _ in range(30):
        if not sandbox_runner.group_alive(result.pid):
            break
        time.sleep(0.1)
    assert not sandbox_runner.group_alive(result.pid) and result.pid not in sandbox_runner._STARTED_GROUPS


@linux_proc
def test_a_background_start_that_hit_an_orphan_says_so(tmp_path):
    from src.tools.command_hints import background_start_note
    port = _free_port()
    orphan = _start({"TE_SANDBOX": "1", "TE_FRAMEWORK_PID": str(_dead_pid()), "TE_FRAMEWORK_STARTED": "1"}, port)
    try:
        log = tmp_path / ".te_background" / "bg.log"
        log.parent.mkdir()
        log.write_text("node:events:497\n      throw er; // Unhandled 'error' event\n\nError: listen EADDRINUSE: address "
                       f"already in use 0.0.0.0:{port}\n", encoding="utf-8")
        with quiet():
            note = asyncio.run(background_start_note(tmp_path, ".te_background/bg.log", _dead_pid(), "npm start &", wait=0))
        assert "the background process has already ENDED" in note
        assert f"The port {port} was held by a program an agent had started in an EARLIER run of TrippleEffect" in note
        assert note.endswith("Start the program again now (with ' &' at the end).") and _gone(orphan)
    finally:
        _cleanup(orphan)


def test_startup_and_shutdown_are_wired():
    main = (REPO / "src" / "main.py").read_text(encoding="utf-8")
    assert "left_over = await stop_orphans(\"startup\")" in main
    assert "stopped_groups = await stop_started_groups(\"shutdown\")" in main
    assert main.index("stop_orphans(\"startup\")") < main.index("yield # Application runs here") < \
        main.index("stop_started_groups(\"shutdown\")")
    check = (REPO / "src" / "utils" / "program_run_check.py").read_text(encoding="utf-8")
    assert "if await free_port_from_orphan(port):" in check


# ============================================================================================ 2. fix tasks of fix tasks
def test_a_fix_task_title_names_the_root_task():
    from src.utils.test_failure_routing import root_verification_label, run_fix_file, run_fix_text
    first = run_fix_text("src/server/server.js", ["the server runs, but http://localhost:3000/ answers 426"],
                         "Create missing server file: public/server/server.js - the server.js file exists", "npm start")
    second = run_fix_text("src/server/server.js", ["answers 426"], first, "npm start")
    third = run_fix_text("src/server/server.js", ["answers 426"], second, "npm start")
    assert third.splitlines()[0] == ("Fix src/server/server.js: the program check of 'Create missing server file: "
                                     "public/server/server.js - the server.js file exists' failed because of this file:")
    assert run_fix_file(third) == "src/server/server.js" and run_fix_file("Kick-off Task 8: Run all tests") is None
    assert root_verification_label("Kick-off Task 8: Run all tests") == "Kick-off Task 8: Run all tests"


PROJECT, SESSION = "WiFi_Snake_Multiplayer", "startup_1795879210"
HAVE_TW = shutil.which("task") is not None
try:
    import tasklib  # noqa: F401
except ImportError:  # pragma: no cover
    HAVE_TW = False
needs_tw = pytest.mark.skipif(not HAVE_TW, reason="real Taskwarrior (task + tasklib) not installed")
needs_python = pytest.mark.skipif(shutil.which("python") is None, reason="no `python` on PATH")


class Agent:
    def __init__(self, agent_id, agent_type="worker", state="worker_wait", status="idle"):
        self.agent_id, self.agent_type, self.state, self.status = agent_id, agent_type, state, status
        self.persona = agent_id
        self.message_history = []
        self.agent_config = {"config": {"project_name_context": PROJECT}}


def _manager(*agents):
    return types.SimpleNamespace(
        agents={a.agent_id: a for a in agents}, current_project=PROJECT, current_session=SESSION,
        state_manager=types.SimpleNamespace(get_agent_team=lambda agent_id: f"team_{PROJECT}",
                                            get_agents_in_team=lambda team_id: [a for a in agents]))


@pytest.fixture
def tasks(tmp_path, monkeypatch):
    import src.tools.project_management as pmt
    from src.config.settings import settings
    from src.utils import program_run_check
    monkeypatch.setattr(program_run_check, "RUN_CHECK_SECONDS", 3.0)
    monkeypatch.setattr(program_run_check, "HTTP_PROBE_DELAY_SECONDS", 1.0)
    monkeypatch.setattr(pmt, "BASE_DIR", tmp_path)
    monkeypatch.setattr(settings, "PROJECTS_BASE_DIR", tmp_path / "projects")
    workspace = tmp_path / "projects" / PROJECT / SESSION / "shared_workspace"
    workspace.mkdir(parents=True)

    async def no_broadcast(_msg):
        return None
    monkeypatch.setattr(pmt, "broadcast", no_broadcast)

    def call(agent_id, manager, **tool_args):
        with quiet():
            return asyncio.run(pmt.ProjectManagementTool().execute(agent_id, tmp_path, project_name=PROJECT,
                                                                   session_name=SESSION, manager=manager, **tool_args))
    call.workspace = workspace
    return call


def _add(call, manager, text, assignee=None):
    extra = {"assignee_agent_id": assignee} if assignee else {}
    result = call("framework", manager, action="add_task", description=text, project_filter=PROJECT, **extra)
    assert result["status"] == "success", result
    return result["task_uuid"]


CRASHING_SERVER = '''import http.server


def run_server():
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), http.server.SimpleHTTPRequestHandler)
    raise RuntimeError("The Werkzeug web server is not designed to run in production.")
    httpd.serve_forever()


if __name__ == '__main__':
    run_server()
'''
GOOD_SERVER = CRASHING_SERVER.replace('    raise RuntimeError("The Werkzeug web server is not designed to run in production.")\n', "")


@needs_tw
@needs_python
def test_a_fix_task_moved_to_another_worker_gets_no_fix_task_of_its_own(tasks):
    from src.utils.test_runs import PASSED, record_test_run
    pm1 = Agent("PM1", "pm", "pm_standby")
    w1, w3, w4 = Agent("W1", state="worker_work", status="processing"), Agent("W3"), Agent("W4", state="worker_work")
    manager = _manager(pm1, w1, w3, w4)
    ws = tasks.workspace
    for rel, text in {"server/server.py": GOOD_SERVER, "docs/README.md": "Start the game: `python server/server.py`\n",
                      "tests/test_server.py": "def test_ok():\n    assert True\n"}.items():
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_text(text, encoding="utf-8")
    t1 = _add(tasks, manager, "Kick-off Task 1: Implement server/server.py with the HTTP server for the game", "W1")
    assert tasks("W1", manager, action="modify_task", task_id=t1, task_progress="finished")["status"] == "success"
    (ws / "server" / "server.py").write_text(CRASHING_SERVER, encoding="utf-8")  # a later change broke the start
    verify = _add(tasks, manager, "Kick-off Task 8: Run the tests and the program to verify that everything works", "W4")
    record_test_run(ws, "python -m pytest -q", PASSED, "1 passed")
    refused = tasks("W4", manager, action="modify_task", task_id=verify, task_progress="finished")
    assert refused.get("error_type") == "run_routed", refused
    fix_uuid = refused["routed"][0]["task_uuid"]
    # PM1 moves the fix task from the busy W1 to W3 (2026-11-29 03:22); W3's finish is refused - by the same problem
    assert tasks("PM1", manager, action="modify_task", task_id=fix_uuid, assignee_agent_id="W3")["status"] == "success"
    again = tasks("W3", manager, action="modify_task", task_id=fix_uuid, task_progress="finished")
    assert again["status"] == "error" and again.get("error_type") != "run_routed", again
    assert "routed" not in again and "the program does not start" in again["message"]
    listed = tasks("framework", manager, action="list_tasks", project_filter=PROJECT)
    fixes = [t for t in listed["tasks"] if t["description"].startswith("Fix server/server.py")]
    assert [t["uuid"] for t in fixes] == [fix_uuid], [t["description"][:120] for t in fixes]


# ============================================================================================ 3. the test command of the notes
def test_the_note_names_the_command_for_the_planned_tests():
    from src.workflows.pm_kickoff_workflow import JS_TEST_LANGUAGE_NOTE, MIXED_STACK_TEST_LINES, with_planned_test_command
    planned = ["src/server/server.js", "tests/test_score_logic/score_logic.test.js", "tests/test_leaderboard/leaderboard.test.js"]
    note = with_planned_test_command(JS_TEST_LANGUAGE_NOTE, planned)
    assert "`node --test tests/test_score_logic/score_logic.test.js tests/test_leaderboard/leaderboard.test.js`" in note
    assert "tests/*.test.js" not in note
    # flat tests: the note stays as it was (Rounds 3c / 3s)
    assert with_planned_test_command(JS_TEST_LANGUAGE_NOTE, ["src/game.js", "tests/game.test.js"]) == JS_TEST_LANGUAGE_NOTE
    assert with_planned_test_command(JS_TEST_LANGUAGE_NOTE, ["src/game.js"]) == JS_TEST_LANGUAGE_NOTE
    lines = [with_planned_test_command(line, planned) for line in MIXED_STACK_TEST_LINES]
    assert any("tests/test_leaderboard/leaderboard.test.js" in line for line in lines)


RUN_PLAN = {
    "roles": ["Coder", "Technical_Writer"],
    "tasks": [
        {"id": "task_1", "description": "Implement server.js with WebSocket connections, player session management, and game "
                                        "state broadcasting for WiFi multiplayer"},
        {"id": "task_2", "description": "Implement src/score_logic.js with player naming, score tracking, win/loss "
                                        "detection, and collision detection"},
        {"id": "task_3", "description": "Build public/client.js to draw snake on canvas, handle keyboard input, and sync "
                                        "with server state"},
        {"id": "task_4", "description": "Implement src/leaderboard.js to store and serve historical scores with HTML display "
                                        "component"},
        {"id": "task_5", "description": "Create public/index.html with game canvas, player name input, score display, and "
                                        "leaderboard table"},
        {"id": "task_6", "depends_on": ["task_2", "task_4"], "description": "Write pytest tests for scoring logic, collision "
                                                                            "detection, and leaderboard functionality in tests/"},
        {"id": "task_8", "depends_on": ["task_6"], "description": "Run all tests and server with simulated clients to verify "
                                                                 "multiplayer functionality works correctly"},
    ],
    "code_base_definitions": "Tech Stack: Node.js (http/https modules), HTML/CSS, JavaScript (standard library only). "
                             "Testing: pytest. No external frameworks or libraries.",
    "project_structure": [
        {"dir": "src", "children": [{"dir": "server", "files": ["server.js"]}, {"dir": "game", "files": ["score_logic.js"]},
                                    {"dir": "leaderboard", "files": ["leaderboard.js"]}, {"dir": "ui", "files": ["index.html"]}]},
        {"dir": "tests", "children": [{"dir": "test_score_logic", "files": ["test_score_logic.py"]},
                                      {"dir": "test_leaderboard", "files": ["test_leaderboard.py"]}]},
        {"dir": "docs", "files": ["README.md"]},
        {"dir": "public", "files": ["index.html", "client.js"]},
    ],
}


def test_the_runs_kickoff_writes_a_test_command_that_finds_its_tests(tmp_path, monkeypatch):
    import src.tools.project_management as pmt
    import src.workflows.pm_kickoff_workflow as pkw
    from src.config.settings import settings
    monkeypatch.setattr(settings, "PROJECTS_BASE_DIR", tmp_path / "projects")
    monkeypatch.setattr(pmt, "TASKLIB_AVAILABLE", False)
    ws = tmp_path / "projects" / PROJECT / SESSION / "shared_workspace"
    ws.mkdir(parents=True)

    class Executor:
        calls = []

        async def execute_tool(self, **kwargs):
            self.calls.append(kwargs["tool_args"])
            n = len(self.calls)
            return {"status": "success", "task_id": n, "task_uuid": f"00000000-0000-0000-0000-{n:012d}"}

    class PlainResult:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)
    monkeypatch.setattr(pkw, "WorkflowResult", PlainResult)

    class PM:
        agent_id, sandbox_path, message_history = "PM1", tmp_path, []
        agent_config = {"config": {"project_name_context": PROJECT}}

        def clear_history(self):
            self.message_history = []
    manager = types.SimpleNamespace(current_project=PROJECT, current_session=SESSION, tool_executor=Executor())
    with quiet():
        assert asyncio.run(pkw.PMKickoffWorkflow().execute(manager, PM(), json.loads(json.dumps(RUN_PLAN)))).success
    md = (ws / "PROJECT_STRUCTURE.md").read_text(encoding="utf-8")
    assert "tests/test_score_logic/score_logic.test.js" in md and "tests/test_leaderboard/leaderboard.test.js" in md
    assert "`node --test tests/*.test.js`" not in md, md
    assert ("run with `node --test tests/test_score_logic/score_logic.test.js tests/test_leaderboard/leaderboard.test.js`"
            in md), md

# END OF FILE tests/unit/test_round5s.py
