# START OF FILE tests/unit/test_round6e.py
"""
Round 6e (run of 2026-12-02 14:13-16:14, Laptop_Snake_Multiplayer, nemotron-3.5-lightning:free / qwen3.5):

* "the page shows up but the game does not run when I press Start Game": public/index.html loaded
  `<script type="module" src="/client.js">`, and client.js began with `import { ... } from '/src/snake.js'`. server.js sent
  only public/ - /src/snake.js was 404, so the module did not run at all and no button had a handler. Round 5w asked
  only for the page's <script src> / stylesheet files (/client.js: 200), and every check between 14:59 and 15:18 found
  the server already running - that path looked at GET / alone;
* 14:15:26 the plan the user was shown as the approval card counted as no answer (Round 6b): admin_ai got "Your turn ended
  without an answer", switched itself to 'work', began writing src/snake.js of PM1's project (refused twice), and at
  14:17:15 the user was told the Admin AI had not answered - with the plan on the screen.
"""
import asyncio
import logging
import shutil
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order
from src.agents.constants import ADMIN_STATE_CONVERSATION, AGENT_TYPE_ADMIN
from src.agents.user_answer import (ANSWERED_BY_KEY, WAITING_ATTR, answered_by_framework, pending_for,
                                    pending_user_message, user_message)

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
ASK = ("Hello :) Please develop a browser based snake game that I can host on my laptop, and access to play via mobile "
       "devices connected to the same wifi")

PAGE = ('<!DOCTYPE html><html><head><title>Laptop Snake Multiplayer</title></head><body>'
        '<h1>Laptop Snake Multiplayer</h1><button class="start-btn" id="startBtn">Start Game</button>'
        '<canvas id="gameCanvas" width="400" height="400"></canvas>'
        '<script type="module" src="/client.js"></script></body></html>')
CLIENT = ("// Client script for Laptop Snake Multiplayer\n"
          "const ws = new WebSocket(`ws://${location.host}/ws`);\n"
          "import { snake, direction, changeDirection, move, getSnake, initSnake, GRID_SIZE, CELL_SIZE } from "
          "'/src/snake.js';\n"
          "document.getElementById('startBtn').addEventListener('click', () => initSnake(GRID_SIZE, GRID_SIZE));\n")
SNAKE = "export const GRID_SIZE = 20;\nexport const CELL_SIZE = 20;\nexport function initSnake() {}\n"


def _server(port):
    """The run's server.js, cut to its static part: it sends public/ only."""
    return ("const http = require('http');\nconst fs = require('fs');\nconst path = require('path');\n"
            "const server = http.createServer((req, res) => {\n"
            "  let filePath = path.join(__dirname, 'public', req.url === '/' || req.url === '' ? 'index.html' : req.url);\n"
            "  fs.readFile(path.normalize(filePath), (err, content) => {\n"
            "    if (err) { res.writeHead(404); res.end('File not found'); return; }\n"
            "    const type = filePath.endsWith('.html') ? 'text/html' : 'text/javascript';\n"
            "    res.writeHead(200, { 'Content-Type': type }); res.end(content);\n  });\n});\n"
            f"const PORT = {port};\nserver.listen(PORT, () => console.log(`Server running on http://localhost:${{PORT}}`));\n")


def _write(root, files):
    for rel, text in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Path(root)


def _free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run(coro):
    return asyncio.run(coro)


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


# ============================================================================================ the imports of a page's scripts
def test_a_modules_imports_are_read():
    from src.utils.program_run_check import script_imports
    code = ("import a from './a.js';\n// import x from '/commented.js'\n/* import y from '/block.js' */\n"
            "export { b } from \"../b.mjs\";\nconst m = await import('/c.js');\nimport WebSocket from 'ws';\n"
            "import '/d.css';\nimport { e,\n  f } from '/e.js';\n")
    assert script_imports(code) == ["./a.js", "../b.mjs", "/c.js", "/d.css", "/e.js"]
    assert script_imports(CLIENT) == ["/src/snake.js"]


def test_the_files_a_page_script_imports_are_asked_for(tmp_path):
    from src.utils.program_run_check import page_asset_paths
    root = _write(tmp_path, {"public/index.html": PAGE, "public/client.js": CLIENT, "src/snake.js": SNAKE})
    assert page_asset_paths(root, "public/index.html") == [
        ("/client.js", "/client.js"), ("/src/snake.js (imported by public/client.js)", "/src/snake.js")]


def test_imports_resolve_against_the_scripts_address_and_are_followed(tmp_path):
    from src.utils.program_run_check import page_asset_paths
    root = _write(tmp_path, {
        "public/index.html": '<html><script type="module" src="js/main.js"></script></html>',
        "public/js/main.js": "import { a } from './lib/a.js';\nimport gone from './missing.js';\nimport x from 'pkg';\n",
        "public/js/lib/a.js": "import { b } from '../../shared/b.js';\nexport const a = 1;\n",
        "public/shared/b.js": "import { a } from '../js/lib/a.js';\nexport const b = 2;\n"})     # a cycle ends
    assert page_asset_paths(root, "public/index.html") == [
        ("js/main.js", "/js/main.js"),
        ("./lib/a.js (imported by public/js/main.js)", "/js/lib/a.js"),
        ("../../shared/b.js (imported by public/js/lib/a.js)", "/shared/b.js")]


def test_the_problem_names_the_import_and_what_it_does(tmp_path):
    from src.utils.program_run_check import page_assets_problem
    text = page_assets_problem(3000, "public/index.html",
                               [("/src/snake.js (imported by public/client.js)", "/src/snake.js", 404)], tmp_path,
                               "server.js")
    assert "`/src/snake.js (imported by public/client.js)` - the browser asks for /src/snake.js, and the server " \
           "answers 404" in text
    assert "stops the WHOLE module: none of its code runs (its buttons do nothing)" in text
    plain = page_assets_problem(3000, "src/ui/index.html", [("../client/client.js", "/client/client.js", 404)])
    assert "WHOLE module" not in plain                                                  # Round 5w's text stays


# ============================================================================================ the real server: fresh and running
@needs_node
def test_a_fresh_start_names_the_missing_import(tmp_path, monkeypatch):
    from src.utils import program_run_check
    monkeypatch.setattr(program_run_check, "RUN_CHECK_SECONDS", 3.0)
    monkeypatch.setattr(program_run_check, "HTTP_PROBE_DELAY_SECONDS", 1.0)
    port = _free_port()
    ws = _write(tmp_path / "ws", {"server.js": _server(port), "public/index.html": PAGE, "public/client.js": CLIENT,
                                  "src/snake.js": SNAKE})
    with quiet():
        problem = run(program_run_check.program_run_problem(ws))
    assert problem and "`/src/snake.js (imported by public/client.js)`" in problem and "answers 404" in problem


@needs_node
@pytest.mark.skipif(not Path("/proc/net/tcp").exists(), reason="needs Linux /proc")
def test_the_running_copy_is_checked_for_its_pages_files_too(tmp_path, monkeypatch):
    from src.utils import program_run_check
    monkeypatch.setattr(program_run_check, "RUN_CHECK_SECONDS", 3.0)
    monkeypatch.setattr(program_run_check, "HTTP_PROBE_DELAY_SECONDS", 1.0)
    port = _free_port()
    ws = _write(tmp_path / "ws", {"server.js": _server(port), "public/index.html": PAGE, "public/client.js": CLIENT,
                                  "src/snake.js": SNAKE})
    copy = subprocess.Popen(["node", "server.js"], cwd=ws, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(1.0)
        assert program_run_check.port_owner_in_workspace(port, ws)
        with quiet():
            problem = run(program_run_check.program_run_problem(ws))
        assert problem and "`/src/snake.js (imported by public/client.js)`" in problem and "answers 404" in problem
        # the fix the problem asks for - snake.js where the server sends from - passes
        _write(ws, {"public/src/snake.js": SNAKE})
        with quiet():
            assert run(program_run_check.program_run_problem(ws)) is None
    finally:
        copy.terminate()
        copy.wait(timeout=10)


# ============================================================================================ the plan card answers the user
def _admin(history, waiting=None):
    agent = SimpleNamespace(agent_id="admin_ai", agent_type=AGENT_TYPE_ADMIN, state=ADMIN_STATE_CONVERSATION,
                            message_history=history)
    setattr(agent, WAITING_ATTR, waiting)
    return agent


def test_the_plan_card_answers_the_users_message():
    typed = user_message(ASK)
    agent = _admin([{"role": "system", "content": "p"}, typed], waiting=typed)
    assert pending_for(agent) is typed                                                 # 14:15:26 before Round 6e
    assert answered_by_framework(agent, "project_pending_approval") is True
    assert typed[ANSWERED_BY_KEY] == "project_pending_approval" and getattr(agent, WAITING_ATTR) is None
    assert pending_for(agent) is None
    again = user_message("and add a leaderboard please")                               # a new message waits again
    agent.message_history.append(again)
    assert pending_user_message(agent.message_history) is again
    assert answered_by_framework(_admin([{"role": "system", "content": "p"}]), "x") is False


def test_a_workflow_card_of_the_admin_ai_answers_the_user():
    source = Path("src/agents/cycle_handler.py").read_text(encoding="utf-8")
    block = source[source.index('elif event_type == "workflow_executed":'):
                   source.index('elif event_type == "malformed_tool_call":')]
    sent = block.index("await self._manager.send_to_ui(workflow_result.ui_message_data)")
    marked = block.index("answered_by_framework(agent")
    assert sent < marked and "== AGENT_TYPE_ADMIN" in block[sent:marked]   # only after the card went out, only the Admin AI

# END OF FILE tests/unit/test_round6e.py
