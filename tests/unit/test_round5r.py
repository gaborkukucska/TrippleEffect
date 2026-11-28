# START OF FILE tests/unit/test_round5r.py
"""
Round 5r: the run of 2026-11-28 15:36 - 22:01 (qwen3.5:4b, WiFi_Multiplayer_Snake_Game): 5 of 10 tasks by 16:33, then nothing
finished for the rest of the run.

1. The kick-off structure put Kick-off Task 2's "server.js" at public/server/server.js (`npm start` ran it), and
   product_check.page_server_problems left every file under public/ out of the server code: Kick-off Task 5 was refused 70
   times (16:29-20:15) and a PM task 9 times with "NO server file of the project sends this page - the project has no file
   that starts a server". No change could clear it; PM1's answer, a second server public/main.js, was invisible too.
2. Behind that finding was a real defect the run check let through: the start block listened on `http.createServer()`
   WITHOUT a request handler (the handler was in createServer(), which nothing called). The server accepted the connection
   and never answered; the probe took the silence for "nothing answered" and passed it.
3. The kick-off planned the server in the folder the server sends to browsers (public/).
4. The provider logged every request's headers in full: Round 5q's Cloudflare Access client id and secret were in every call
   of the log, and the answers' Set-Cookie (a CF_Authorization session token) too - and collect.py exported them.
5. The laptop slept twice (15:47-16:09, 20:19-22:00): 2 h 6 min frozen, and nothing said so.
"""
import asyncio
import importlib.util
import json
import logging
import shutil
import socket
import types
from contextlib import contextmanager
from pathlib import Path

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order

REPO = Path(__file__).resolve().parents[2]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


def _write(root, files):
    for rel, text in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Path(root)


def _free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _collect_module():
    spec = importlib.util.spec_from_file_location("te_collect_5r", REPO / "collect.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The run's files, shortened: the page loads /client.js, which asks the server for /ws and /api/players and opens a
# WebSocket; public/server/server.js (what `npm start` runs) has a createServer() that sends the page and a start block
# that listens on a NEW http.createServer() without a handler.
INDEX_HTML = """<!DOCTYPE html>
<html><head><title>WiFi Snake</title></head>
<body><canvas id="game"></canvas>
<script src="/client.js"></script>
</body></html>
"""
CLIENT_JS = """const socket = new WebSocket('ws://' + window.location.host + '/ws');
async function register(name) {
    const response = await fetch('/ws', { method: 'POST', body: JSON.stringify({ name }) });
    return response.json();
}
fetch('/api/players').then(r => r.json());
"""
PACKAGE = '{"name": "wifi-snake", "version": "1.0.0", "main": "public/server/server.js", ' \
          '"scripts": {"start": "node public/server/server.js"}}'
SILENT_SERVER = """const WebSocket = require('ws');
const fs = require('fs');
const http = require("http");
const path = require('path');

const PORT = 3000;
const HOST = '0.0.0.0';
let wss = null;

/**
 * Create HTTP server with WebSocket support
 */
function createServer() {
    const server = http.createServer((req, res) => {
        if (req.url === '/' || req.url === '/index.html') {
            fs.readFile(path.join(__dirname, '..', 'index.html'), 'utf8', (err, data) => {
                res.writeHead(200, { 'Content-Type': 'text/html' });
                res.end(data);
            });
        } else if (req.url === '/client.js') {
            fs.readFile(path.join(__dirname, '..', 'client.js'), 'utf8', (err, data) => {
                res.writeHead(200, { 'Content-Type': 'application/javascript' });
                res.end(data);
            });
        } else if (req.url === '/api/players') {
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end('[]');
        } else if (req.url === '/ws') {
            res.writeHead(400);
            res.end('WebSocket only');
        } else {
            res.writeHead(404);
            res.end('Not Found');
        }
    });
    return { server };
}

module.exports = { createServer };

// Start the server when this file is run directly
if (require.main === module) {
    const httpServer = http.createServer();
    wss = new WebSocket.Server({ server: httpServer });
    const server = httpServer;
    server.listen(PORT, HOST, () => {
        console.log(`Server running on http://${HOST}:${PORT}`);
    });
    console.log('Server started successfully');
}
"""
FIXED_SERVER = SILENT_SERVER.replace("""    const httpServer = http.createServer();
    wss = new WebSocket.Server({ server: httpServer });
    const server = httpServer;""", """    const { server } = createServer();
    wss = new WebSocket.Server({ server });""")
STUB_WS = "module.exports = { Server: class { constructor(options) { this.options = options; } on() {} } };\n"


def _run_workspace(root, server=SILENT_SERVER, port=3000):
    return _write(root, {"public/index.html": INDEX_HTML, "public/client.js": CLIENT_JS, "package.json": PACKAGE,
                         "public/server/server.js": server.replace("const PORT = 3000;", f"const PORT = {port};"),
                         "node_modules/ws/index.js": STUB_WS, "src/game_logic.js": "module.exports = {};\n"})


# ============================================================================================ 1. a server in public/
def test_the_start_file_in_public_is_the_projects_server(tmp_path):
    from src.utils.product_check import page_server_problems
    root = _run_workspace(tmp_path)
    # 16:29-20:15: "NO server file of the project sends this page - the project has no file that starts a server"
    assert page_server_problems(root) == []
    # the same page without any server file: the finding stays
    (root / "public" / "server" / "server.js").unlink()
    problems = page_server_problems(root)
    assert len(problems) == 1 and problems[0].startswith("`public/index.html` needs a server (it uses fetch('/ws'), a "
                                                         "WebSocket), but NO server file of the project sends this page")


def test_which_files_in_a_page_folder_are_server_code(tmp_path):
    from src.utils.product_check import counts_as_server_file, page_loaded_files
    root = _run_workspace(tmp_path)
    browser = page_loaded_files(root, ["public/index.html"])
    assert browser == {"public/client.js"}
    server = (root / "public" / "server" / "server.js").read_text(encoding="utf-8")
    # the file the project starts counts, wherever it lies
    assert counts_as_server_file("public/server/server.js", server, "public/server/server.js", browser)
    # PM1's public/main.js (16:38): no page loads it, and it requires http - server code
    main_js = "const http = require('http');\nconst server = http.createServer(handler);\nserver.listen(3000);\n"
    assert counts_as_server_file("public/main.js", main_js, "public/server/server.js", browser)
    # the page's own script never counts, even with server-looking code in it
    assert not counts_as_server_file("public/client.js", "server.listen(3000);\nrequire('http');\n", None, browser)
    # browser code in public/ that no page loads directly (a module imported by the page's script) is no server
    assert not counts_as_server_file("public/game/render.js", "export function draw(ctx) { ctx.fill(); }\n", None, browser)
    # files outside the page folders are judged as before; tests never count
    assert counts_as_server_file("src/server.js", "", None, browser)
    assert not counts_as_server_file("tests/server/server.js", "require('http')", None, browser)


def test_a_page_script_in_public_is_still_no_server(tmp_path):
    from src.utils.product_check import page_server_problems
    root = _write(tmp_path, {"public/index.html": INDEX_HTML,
                             "public/client.js": CLIENT_JS + "\nconst server = { listen() {} };\nserver.listen(1);\n"})
    problems = page_server_problems(root)
    assert len(problems) == 1 and "the project has no file that starts a server" in problems[0]


# ============================================================================================ 2. a server that never answers
@needs_node
def test_a_server_that_accepts_and_never_answers_is_named(tmp_path, monkeypatch):
    from src.utils import program_run_check
    monkeypatch.setattr(program_run_check, "RUN_CHECK_SECONDS", 5.0)
    monkeypatch.setattr(program_run_check, "HTTP_PROBE_DELAY_SECONDS", 1.5)
    port = _free_port()
    root = _run_workspace(tmp_path, port=port)
    with quiet():
        problem = asyncio.run(program_run_check.program_run_problem(root))
    assert problem and problem.startswith(f"the server runs, but http://localhost:{port}/ never answers: it accepts the "
                                          "connection and sends NOTHING"), problem
    assert "`http.createServer()` WITHOUT a request handler (line 43)" in problem
    assert "`createServer()` (line 13) DOES make a server with a request handler, but the start block (line 42) never " \
           "calls it" in problem
    # the start block listens on the server createServer() makes: the page comes, nothing to say
    _run_workspace(tmp_path, server=FIXED_SERVER, port=port)
    with quiet():
        assert asyncio.run(program_run_check.program_run_problem(root)) is None


def test_the_probe_tells_silence_from_no_connection():
    from src.utils.program_run_check import SILENT_ANSWER, _http_probe
    from src.utils import program_run_check

    async def scenario():
        async def silent(reader, writer):
            await asyncio.sleep(5)
            writer.close()
        server = await asyncio.start_server(silent, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        program_run_check.HTTP_PROBE_TIMEOUT_SECONDS, old = 0.5, program_run_check.HTTP_PROBE_TIMEOUT_SECONDS
        try:
            heard = await _http_probe(port)
        finally:
            program_run_check.HTTP_PROBE_TIMEOUT_SECONDS = old
            server.close()
        return heard, port
    heard, port = asyncio.run(scenario())
    assert heard == SILENT_ANSWER
    assert asyncio.run(_http_probe(port)) is None  # closed: no connection at all


def test_silence_is_named_only_for_an_http_server(tmp_path):
    from src.utils.program_run_check import SILENT_ANSWER, _page_problem, silent_server_cause
    root = _write(tmp_path, {"server.js": SILENT_SERVER, "game_server.py": "import socket\ns = socket.socket()\ns.listen(5)\n",
                             "ws_server.py": "import websockets\nwebsockets.serve(handler, '0.0.0.0', 8765)\n"})
    pages = ["public/index.html"]
    assert "never answers" in _page_problem(SILENT_ANSWER, 3000, pages, "", root, "server.js")
    # a raw socket server or a WebSocket-only server: silence is "nothing answered", as before Round 5r
    assert _page_problem(SILENT_ANSWER, 5000, pages, "", root, "game_server.py") is None
    assert _page_problem(SILENT_ANSWER, 8765, pages, "", root, "ws_server.py") is None
    assert _page_problem(SILENT_ANSWER, 3000, pages) is None  # no entry known
    # a handler-less server that adds its handler with .on('request', ...) gets no cause named
    assert silent_server_cause("const s = http.createServer();\ns.on('request', (q, r) => r.end('x'));\ns.listen(1);\n") == ""
    assert "WITHOUT a request handler (line 1)" in silent_server_cause("const s = require('http').createServer();\n"
                                                                       "s.listen(1);\n")


def test_the_run_check_findings_of_round_5i_and_5n_are_unchanged():
    from src.utils.program_run_check import _page_problem
    assert _page_problem(None, 3000, ["public/index.html"]) is None
    assert _page_problem((200, "text/html", "<html>"), 3000, ["public/index.html"]) is None
    assert "does not answer HTTP" in _page_problem((0, "", '{"type":"hello"}'), 3000, ["public/index.html"])
    assert "answers 200 with an EMPTY page" in _page_problem((200, "text/html", ""), 3000, ["public/index.html"])
    assert "answers 404" in _page_problem((404, "text/plain", "Not Found"), 3000, ["public/index.html"])


# ============================================================================================ 3. the kick-off
# The plan PM1 sent at 15:37:59 (tasks shortened to the files they name)
RUN_PLAN = {
    "roles": ["Coder", "Technical_Writer"],
    "tasks": [
        {"id": "task_1", "description": "Implement core snake game mechanics (movement, collision detection, food "
                                        "spawning, score tracking) in src/game_logic.js"},
        {"id": "task_2", "depends_on": ["task_1"], "description": "Create Node.js HTTP server with WebSocket support for "
                                                                  "multiplayer communication and player registration in server.js"},
        {"id": "task_3", "depends_on": ["task_1"], "description": "Build HTML game interface with canvas and player input "
                                                                  "forms in public/index.html"},
        {"id": "task_4", "depends_on": ["task_1"], "description": "Implement client-side game rendering and input handling "
                                                                  "in public/client.js"},
        {"id": "task_5", "depends_on": ["task_1", "task_2"], "description": "Add player name input and authentication in "
                                                                            "public/client.js and server.js"},
    ],
    "project_structure": [
        {"dir": "src", "children": [{"dir": "game_logic", "files": ["game_logic.js"]}]},
        {"dir": "public", "children": [{"dir": "index", "files": ["index.html", "client.js"]},
                                       {"dir": "server", "files": ["server.js"]}]},
    ],
}


def test_a_server_file_named_bare_is_not_planned_in_public():
    from src.workflows.pm_kickoff_workflow import server_files_out_of_page_folders
    tasks = [t["description"] for t in RUN_PLAN["tasks"]]
    planned, notes = server_files_out_of_page_folders(["src/game_logic.js", "public/index.html", "public/client.js",
                                                       "public/server/server.js"], tasks)
    assert planned == ["src/game_logic.js", "public/index.html", "public/client.js", "server.js"]
    assert notes and notes[0].startswith("Planned file 'public/server/server.js' moved to 'server.js'")
    # a browser script named bare stays where the structure put it, also in a task that mentions the server
    kept, none = server_files_out_of_page_folders(["public/js/client.js", "public/main.js"],
                                                  ["Write client.js and main.js that talk to the WebSocket server"])
    assert kept == ["public/js/client.js", "public/main.js"] and none == []
    # a task that names the folder keeps it; a server planned outside the page folders is not moved
    assert server_files_out_of_page_folders(["public/server/server.js"], ["Create the HTTP server in "
                                                                          "public/server/server.js"])[0] == ["public/server/server.js"]
    assert server_files_out_of_page_folders(["src/server/server.js"], ["Create the HTTP server in server.js"])[0] == [
        "src/server/server.js"]
    # a file named bare by a task that is not about a server is left alone
    assert server_files_out_of_page_folders(["static/server_config.js"], ["Write the colours in server_config.js"])[0] == [
        "static/server_config.js"]


def test_the_runs_kickoff_plans_the_server_at_the_root(tmp_path, monkeypatch):
    import src.tools.project_management as pmt
    import src.workflows.pm_kickoff_workflow as pkw
    from src.config.settings import settings
    project, session = "WiFi_Multiplayer_Snake_Game", "startup_1795851399"
    monkeypatch.setattr(settings, "PROJECTS_BASE_DIR", tmp_path / "projects")
    monkeypatch.setattr(pmt, "TASKLIB_AVAILABLE", False)
    ws = tmp_path / "projects" / project / session / "shared_workspace"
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
        agent_config = {"config": {"project_name_context": project}}

        def clear_history(self):
            self.message_history = []
    manager = types.SimpleNamespace(current_project=project, current_session=session, tool_executor=Executor())
    with quiet():
        assert asyncio.run(pkw.PMKickoffWorkflow().execute(manager, PM(), json.loads(json.dumps(RUN_PLAN)))).success
    md = (ws / "PROJECT_STRUCTURE.md").read_text(encoding="utf-8")
    files_to_create = md.split("## Files To Create", 1)[1]
    assert "- server.js" in files_to_create and "public/server" not in md, md
    assert "- public/index.html" in files_to_create and "- public/client.js" in files_to_create
    assert not (ws / "public" / "server").exists() and (ws / "public").is_dir()


# ============================================================================================ 4. credentials in the log
def test_credential_headers_are_masked_for_the_log():
    from src.config.ollama_auth import loggable_headers
    shown = loggable_headers({"Host": "ollama.example.com", "Accept": "application/json",
                              "CF-Access-Client-Id": "0123456789abcdef.access", "CF-Access-Client-Secret": "cfast_" + "x" * 40,
                              "Authorization": "Bearer key-123", "Set-Cookie": "CF_Authorization=eyJhbGciOi.payload; path=/"})
    assert shown["Host"] == "ollama.example.com" and shown["Accept"] == "application/json"
    assert shown["CF-Access-Client-Id"] == "[REDACTED: 23 chars]"
    assert shown["CF-Access-Client-Secret"] == "[REDACTED: 46 chars]"
    assert shown["Authorization"] == "[REDACTED: 14 chars]" and shown["Set-Cookie"].startswith("[REDACTED")
    assert "cfast_" not in str(shown) and "eyJ" not in str(shown)
    # aiohttp's CIMultiDictProxy and a list of pairs work too; nothing raises
    from multidict import CIMultiDict, CIMultiDictProxy
    assert loggable_headers(CIMultiDictProxy(CIMultiDict([("cookie", "a=b")]))) == {"cookie": "[REDACTED: 3 chars]"}
    assert loggable_headers([("X", "1")]) == {"X": "1"} and loggable_headers(None) == {} and loggable_headers(5) == {}


def test_the_provider_logs_headers_only_masked():
    source = (REPO / "src" / "llm_providers" / "ollama_provider.py").read_text(encoding="utf-8")
    assert "dict(req_info.headers)" not in source and "dict(response.headers)" not in source
    assert "Request Headers Sent: {loggable_headers(req_info.headers)}" in source
    assert "Response Headers Received: {loggable_headers(response.headers)}" in source


def test_collect_redacts_credentials_in_the_log_files(tmp_path):
    collect = _collect_module()
    line = ("2026-11-28 15:38:15,371 - src.llm_providers.ollama_provider - INFO - Request Headers Sent: {'Host': "
            "'ollama.example.com', 'CF-Access-Client-Id': 'db07.access', 'CF-Access-Client-Secret': 'cfast_abcdefghij', "
            "'Content-Type': 'application/json'}")
    shown, count = collect.redact_log_secrets(line)
    assert count == 2 and "cfast_" not in shown and "db07.access" not in shown
    assert "'CF-Access-Client-Secret': '[REDACTED: 16 chars]'" in shown and "'Content-Type': 'application/json'" in shown
    # a line cut off inside the value (zz_events.txt keeps 300 characters)
    cut, n = collect.redact_log_secrets("Response Headers Received: {'Set-Cookie': 'CF_Authorization=eyJ0eXAiOiJKV1Qi ...[+40 chars]")
    assert n == 1 and "eyJ0" not in cut
    # an already masked header is left as it is
    assert collect.redact_log_secrets("{'Authorization': '[REDACTED: 9 chars]'}")[1] == 0
    # the .env values of credentials are redacted wherever they appear
    (tmp_path / ".env").write_text("OLLAMA_CF_ACCESS_CLIENT_SECRET=cfast_TESTSECRETVALUE\nOLLAMA_CF_ACCESS_CLIENT_ID=abc123.access\n"
                                   "OLLAMA_API_URLS=https://ollama.example.com\nMAX_TOKENS=4096\nSHORT_TOKEN=abc\n", encoding="utf-8")
    known = collect.env_secret_values(tmp_path)
    assert known == ["cfast_TESTSECRETVALUE", "abc123.access"]
    text, hidden = collect.redact_log_secrets("url https://x?token=cfast_TESTSECRETVALUE id abc123.access", known)
    assert hidden == 2 and "cfast_TEST" not in text and "abc123.access" not in text


def test_collect_lists_the_times_the_run_was_frozen():
    collect = _collect_module()
    log = "\n".join([
        "2026-11-28 15:47:42,903 - src.api.websocket_manager - INFO - New WebSocket connection",
        "2026-11-28 15:47:42,907 - src.api.websocket_manager - INFO - Sent chat history",
        "2026-11-28 16:13:10,301 - src.llm_providers.ollama_provider - ERROR - OllamaProvider: no data for 220.6s",
        "2026-11-28 16:13:40,000 - src.utils.host_sleep - WARNING - Host sleep detected: the computer was suspended for "
        "about 22 min (15:47:43 - 16:09:30, 1307 s).",
        "2026-11-28 16:14:00,000 - x - INFO - later",
    ])
    gaps = collect.log_gaps(collect.parse_entries(log))
    assert gaps[0] == "15:47:42 -> 16:13:10  (25 min without a log entry: the computer asleep, or the process stopped)"
    assert gaps[1].startswith("16:13:40  Host sleep detected: the computer was suspended for about 22 min")
    assert len(gaps) == 2


# ============================================================================================ 5. host sleep
def test_a_sleep_is_the_jump_of_the_suspend_clock():
    from src.utils.host_sleep import slept_seconds, sleep_notice
    assert slept_seconds((1000.0, 50.0), (1030.0, 80.0)) == 0.0          # awake: both clocks moved 30 s
    assert slept_seconds((1000.0, 50.0), (7030.0, 80.0)) == 6000.0       # 100 min asleep, 30 s awake
    assert slept_seconds((1000.0, 50.0), (1020.0, 80.0)) == 0.0          # a wall clock set back is no sleep
    notice = sleep_notice(6000.0, 1_795_870_810.0)
    assert notice.startswith("😴 This computer was asleep for about 1 h 40 min") and "./run.sh" in notice


def test_the_watcher_reports_one_sleep(monkeypatch):
    from src.utils import host_sleep
    sent = []

    class Manager:
        async def send_to_ui(self, message):
            sent.append(message)
    readings = iter([(0.0, 0.0), (30.0, 30.0), (6060.0, 60.0), (6090.0, 90.0)])
    current = {}

    def clock():
        current["now"] = next(readings)
        return current["now"][0]

    async def no_wait(_seconds):
        return None

    async def scenario():
        monkeypatch.setattr(host_sleep.asyncio, "sleep", no_wait)
        task = asyncio.ensure_future(host_sleep.watch_host_sleep(Manager(), clock=clock,
                                                                 monotonic=lambda: current["now"][1]))
        for _ in range(50):
            await asyncio.wait([task], timeout=0)
            if task.done():
                break
        if not task.done():
            task.cancel()
    with quiet():
        asyncio.run(scenario())  # the iterator runs out: the watcher stops by itself (it never raises)
    assert len(sent) == 1 and sent[0]["type"] == "host_sleep" and sent[0]["slept_seconds"] == 6000
    assert sent[0]["content"].startswith("😴 This computer was asleep for about 1 h 40 min")


def test_run_sh_and_the_app_keep_the_computer_awake():
    run_sh = (REPO / "run.sh").read_text(encoding="utf-8")
    assert 'INHIBIT=(systemd-inhibit --what=sleep:idle --who=TrippleEffect' in run_sh
    assert '"${INHIBIT[@]}" "$VENV_DIR/bin/python" -m src.main' in run_sh
    assert 'TE_INHIBIT_SLEEP:-1' in run_sh and "</dev/null" in run_sh and "timeout 5 systemd-inhibit" in run_sh
    main = (REPO / "src" / "main.py").read_text(encoding="utf-8")
    assert "asyncio.create_task(watch_host_sleep(agent_manager_instance))" in main and "sleep_watch_task.cancel()" in main
    handlers = (REPO / "static" / "js" / "handlers.js").read_text(encoding="utf-8")
    assert "case 'host_sleep':" in handlers

# END OF FILE tests/unit/test_round5r.py
