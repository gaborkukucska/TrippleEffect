# START OF FILE tests/unit/test_round5w.py
"""
Round 5w: the run of 2026-12-01 14:55 (WiFi_Snake_Multiplayer, qwen3.5:4b on the Ollama server behind the Cloudflare
tunnel). The project put its page in src/ui/, its browser script in src/client/ and its server in src/server/.

1. W1's Kick-off Task 1 was refused 8 times (15:00-15:21) with "`src/ui/index.html` ... NO server file of the project
   sends this page" while src/server/server.js sent it: `express.static(path.join(__dirname, '..', 'ui'))`. Only the
   page's FIRST folder (`src`) was looked for in the server code.
2. The page loaded `<script src="../client/client.js">`; the server sent src/ui/ for GET /, so a browser asked for
   /client/client.js and got 404 - every file existed, the game could not run, and no check said so. The run check now
   asks for the page's script / style files the way a browser does.
"""
import asyncio
import logging
import socket
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order

SERVER_JS = """const express = require('express');
const http = require('http');
const { Server } = require('ws');
const path = require('path');
const app = express();
const server = http.createServer(app);
const wss = new Server({ server });
// Serve static files from src/ui directory
app.use(express.static(path.join(__dirname, '..', 'ui')));
wss.on('connection', (ws) => { ws.on('message', () => {}); });
server.listen(3000);
"""
PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Snake</title><link rel="stylesheet" href="style.css"></head>
<body><canvas id="board"></canvas>
<script src="../client/client.js"></script>
<script src="https://cdn.example.com/lib.js"></script>
<script>const ws = new WebSocket(`ws://${location.host}`);</script>
</body></html>
"""


def run(coro):
    return asyncio.run(coro)


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ============================================================================================ 1. the page's own folder
def test_the_folder_names_of_a_page():
    from src.utils.product_check import page_folder_names
    assert page_folder_names("src/ui/index.html") == ["src", "ui", "src/ui"]
    assert page_folder_names("public/index.html") == ["public"]
    assert page_folder_names("public/game/index.html") == ["public", "game", "public/game"]
    assert page_folder_names("index.html") == []


def test_a_page_served_from_its_own_folder_is_served(tmp_path):
    from src.utils.product_check import page_server_problems
    root = _write(tmp_path, {"src/server/server.js": SERVER_JS, "src/ui/index.html": PAGE, "src/ui/style.css": "body{}",
                             "src/client/client.js": "const board = document.getElementById('board');\n",
                             "package.json": '{"scripts": {"start": "node src/server/server.js"}}'})
    with quiet():
        assert page_server_problems(root) == []                                       # 2026-12-01 15:21: refused
    # still named: a server that sends a different folder
    (root / "src/server/server.js").write_text(SERVER_JS.replace("'ui'", "'public'"), encoding="utf-8")
    with quiet():
        problems = page_server_problems(root)
    assert problems and "NO server file of the project sends this page" in problems[0]


def test_a_file_in_a_served_folder_is_used(tmp_path):
    from src.utils.product_check import unused_modules
    root = _write(tmp_path, {"src/server/server.js": SERVER_JS, "src/ui/index.html": PAGE,
                             "src/ui/sounds.js": "function beep() { return 1; }\n",
                             "package.json": '{"scripts": {"start": "node src/server/server.js"}}'})
    with quiet():
        assert not [rel for rel, _n, _w in unused_modules(root) if rel == "src/ui/sounds.js"]
        (root / "src/server/server.js").write_text(SERVER_JS.replace("'ui'", "'public'"), encoding="utf-8")
        assert [rel for rel, _n, _w in unused_modules(root) if rel == "src/ui/sounds.js"]


# ============================================================================================ 2. the page's files, as a browser asks
def test_the_addresses_a_browser_asks_for(tmp_path):
    from src.utils.program_run_check import page_asset_paths, served_page
    root = _write(tmp_path, {"src/ui/index.html": PAGE + '<script src="js/app.js?v=2"></script>'
                                                         '<script src="/abs/main.js" type="module"></script>'
                                                         '<script src="data:text/javascript,1"></script>'
                                                         '<script src="//cdn.example.com/x.js"></script>',
                             "public/other.html": "<!DOCTYPE html><html><body>other</body></html>",
                             "src/ui/style.css": "body{}", "src/client/client.js": "1", "src/ui/js/app.js": "1",
                             "public/abs/main.js": "1"})
    assert page_asset_paths(root, "src/ui/index.html") == [
        ("../client/client.js", "/client/client.js"), ("js/app.js?v=2", "/js/app.js?v=2"), ("/abs/main.js", "/abs/main.js"),
        ("style.css", "/style.css")]
    (root / "src/ui/style.css").unlink()                                                 # not in the project: not asked for
    assert ("style.css", "/style.css") not in page_asset_paths(root, "src/ui/index.html")
    pages = ["public/other.html", "src/ui/index.html"]
    assert served_page(root, pages, '<!DOCTYPE html> <html lang="en"><head><meta charset="utf-8"><title>Snake</title>') \
        == "src/ui/index.html"
    assert served_page(root, pages, "<html><body>Something else") is None and served_page(root, pages, "") is None


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _python_project(tmp_path: Path, extra_route: bool) -> Path:
    port = _free_port()
    server = (
        "import functools, http.server, os\n"
        "HERE = os.path.dirname(os.path.abspath(__file__))\n"
        f"PORT = {port}\n"
        "class Handler(http.server.SimpleHTTPRequestHandler):\n"
        "    def translate_path(self, path):\n"
        + ("        if path.startswith('/client/'):\n"
           "            return os.path.join(HERE, '..', 'client', path[len('/client/'):])\n" if extra_route else "")
        + "        return super().translate_path(path)\n"
        "handler = functools.partial(Handler, directory=os.path.join(HERE, '..', 'ui'))\n"
        "http.server.ThreadingHTTPServer(('127.0.0.1', PORT), handler).serve_forever()\n")
    return _write(tmp_path, {"src/server/server.py": server, "src/ui/index.html": PAGE.replace(
        "<script>const ws = new WebSocket(`ws://${location.host}`);</script>\n", ""),
        "src/ui/style.css": "body{}", "src/client/client.js": "console.log('snake');\n"})


@pytest.mark.skipif(sys.platform.startswith("win"), reason="POSIX shell needed")
def test_the_run_check_names_a_script_the_browser_cannot_load(tmp_path):
    from src.utils.program_run_check import program_run_problem
    root = _python_project(tmp_path, extra_route=False)
    with quiet():
        problem = run(program_run_problem(root))
    assert problem and problem.startswith("the server runs and sends the page src/ui/index.html for GET /, but not the "
                                          "files the page loads: `../client/client.js` - the browser asks for "
                                          "/client/client.js, and the server answers 404.")
    assert "style.css" not in problem and "cdn.example.com" not in problem             # sent / another site
    assert "against the page's ADDRESS" in problem and "/client/client.js` after starting the server" in problem


@pytest.mark.skipif(sys.platform.startswith("win"), reason="POSIX shell needed")
def test_the_run_check_passes_when_the_server_sends_the_script(tmp_path):
    from src.utils.program_run_check import program_run_problem
    root = _python_project(tmp_path, extra_route=True)
    with quiet():
        assert run(program_run_problem(root)) is None


def test_the_problem_text_without_a_server_file():
    from src.utils.program_run_check import page_assets_problem
    assert page_assets_problem(3000, "src/ui/index.html", []) is None
    text = page_assets_problem(3000, "src/ui/index.html", [("../client/client.js", "/client/client.js", 404)])
    assert "Make the server send each file at the address the browser asks for, or keep" in text


def test_the_express_example(tmp_path):
    from src.utils.program_run_check import page_assets_problem
    root = _write(tmp_path, {"src/server/server.js": SERVER_JS})
    text = page_assets_problem(3000, "src/ui/index.html", [("../client/client.js", "/client/client.js", 404)], root,
                               "src/server/server.js")
    assert "(with express, e.g. `app.use('/client', express.static(path.join(__dirname, '..', 'client')))` - the " \
           "folder's path seen from the server file)" in text


def test_a_stopped_server_or_a_redirect_is_not_judged(monkeypatch, tmp_path):
    import src.utils.program_run_check as check
    root = _write(tmp_path, {"index.html": '<html><script src="a.js"></script><script src="b.js"></script>'
                                           '<script src="c.js"></script></html>', "a.js": "1", "b.js": "1", "c.js": "1"})
    answers = {"/a.js": None, "/b.js": (302, "text/html", ""), "/c.js": (500, "text/plain", "boom")}

    async def fake_probe(port, path="/"):
        return answers[path]
    monkeypatch.setattr(check, "_http_probe", fake_probe)
    assert run(check.missing_page_assets(3000, root, "index.html")) == [("c.js", "/c.js", 500)]


# END OF FILE tests/unit/test_round5w.py
