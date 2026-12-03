# START OF FILE src/utils/program_run_check.py
"""
Does the project's program START? (Round 4d)

2026-10-28 20:03-23:38 (WiFi_Snake_Game, qwen3.5:4b) every task was finished, the last one "Kick-off Task 9: Run the server
and test on multiple devices to verify all features work correctly" with "All tests are now passing" - and the game could not
be played:
* src/server.js defined startServers() (it calls server.listen()) but nothing called it: `node src/server.js` ended at once
  with no output. W3 had run it at 21:56:32 (`node src/server.js &`), read the empty log and went back to the tests.
* the server answered every request with JSON - GET / never sent the page src/index/index.html.
* the README told the user to run `npm install` and `npm start`, but the project had no package.json (npm: ENOENT).
The tests passed because they mocked the server. A task that says to run / start the server or the program is finished only
when the program starts and keeps running - and, for a project with a web page, when the server sends a page for GET /.

* is_program_run_task(): the task text says to run / start / launch the server, app, program or game.
* server_entry(): the project's server entry (the "start" script of package.json, a README command, or the JS / Python file
  that starts a server) - None for a project without server code (a CLI program is not judged).
* program_run_problem(): runs the entry for RUN_CHECK_SECONDS; the reason it does not work, or None.
* readme_command_problems(): README commands that cannot work (npm without package.json, a script package.json lacks, a file
  that does not exist and is not planned).
Never raises; a check that cannot run (commands disabled, the port in use) blocks nothing.
"""
import asyncio
import json
import logging
import os
import re
import shlex
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

RUN_CHECK_SECONDS = 6.0
HTTP_PROBE_DELAY_SECONDS = 2.5
HTTP_PROBE_TIMEOUT_SECONDS = 2.0
MAX_SOURCE_BYTES = 400_000
_SKIP_DIRS = frozenset({"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", "coverage",
                        ".te_background", "tests", "test", "__tests__", "spec"})

_RUN_TASK_RE = re.compile(
    r"\b(?:run|runs|running|start|starts|starting|launch|launches|host|hosts|serve|serves|deploy|deploys)\b[^.\n]{0,40}?"
    r"\b(?:server|app|application|program|game|website|web ?site|project)\b", re.IGNORECASE)
# Round 5d: + a WebSocket server (2026-11-11: src/network_server.js with `new WebSocket.Server({ port })` was no "server
# code", so the project's start command was never run by the check)
_JS_SERVER_RE = re.compile(r"\.listen\s*\(|\bcreateServer\s*\(|\bWebSocket(?:\.Server|Server)\s*\(")
# Round 5i: + the standard library's socket and socketserver servers, asyncio / websockets / aiohttp / wsgiref (2026-11-17
# WiFi_Snake_Multiplayer: server/server.py with `socketserver.ThreadingTCPServer(...)`, `target=httpd.serve_forever` and a
# raw `socket.socket()` + `.listen(10)` was no "server code" - the audit never started it, and it crashed on every start)
_PY_SERVER_RE = re.compile(
    r"\bserve_forever\b|\bapp\.run\s*\(|\buvicorn\.run\s*\(|\b(?:Threading|Forking)?HTTPServer\s*\(|\bsocketio\.run\s*\(|"
    r"\b(?:Threading|Forking)?(?:TCP|UDP|UnixStream)Server\s*\(|\basyncio\.start_server\s*\(|"
    r"\bwebsockets\.(?:server\.)?serve\s*\(|\bweb\.run_app\s*\(|\bmake_server\s*\(")
# a socket's .listen() is a server only in a file that makes sockets (turtle's `screen.listen()` reads keys)
_PY_LISTEN_RE = re.compile(r"\.listen\s*\(")
_PY_SOCKET_RE = re.compile(r"^\s*(?:import\s+socket\b|from\s+socket\s+import\b)|\bsocket\.socket\s*\(", re.MULTILINE)
_PY_APP_RE = re.compile(r"^\w+\s*=\s*Flask\s*\(", re.MULTILINE)
_ENTRY_NAMES = ("server.js", "app.js", "index.js", "main.js", "server.mjs", "app.mjs", "server.py", "app.py", "main.py")
_PORT_RES = (
    re.compile(r"\b(?:const|let|var)\s+(?:PORT|port|HTTP_PORT|SERVER_PORT)\s*=\s*(?:process\.env\.\w+\s*(?:\|\||\?\?)\s*)?"
               r"(?:Number\(|parseInt\()?['\"]?(\d{2,5})"),
    re.compile(r"\.listen\s*\(\s*(?:process\.env\.\w+\s*(?:\|\||\?\?)\s*)?(\d{2,5})\b"),
    re.compile(r"\b(?:PORT|port)\s*=\s*(?:int\()?(?:os\.environ\.get\([^)]*?,\s*)?['\"]?(\d{2,5})"),
    re.compile(r"\bport\s*=\s*(\d{2,5})\b"),
)
# Round 5i: a Python file's port - `.listen(10)` is a socket's backlog there, not a port (it read 10 for server/server.py);
# `port: int = 8080` (a typed default), `sock.bind(('0.0.0.0', 8080))`, `HTTPServer(('', 8000), Handler)`
_PY_PORT_RES = (
    re.compile(r"\b(?:PORT|port|HTTP_PORT|SERVER_PORT)\s*(?::\s*int\s*)?=\s*(?:int\()?(?:os\.environ\.get\([^)]*?,\s*)?"
               r"['\"]?(\d{2,5})\b"),
    re.compile(r"\.bind\s*\(\s*\(\s*['\"][^'\"]*['\"]\s*,\s*(\d{2,5})\s*\)"),
    re.compile(r"(?:Server|make_server)\s*\(\s*\(\s*['\"][^'\"]*['\"]\s*,\s*(\d{2,5})\s*\)"),
    re.compile(r"\bport\s*=\s*(\d{2,5})\b"),
)
_README_NAMES = ("README.md", "readme.md", "Readme.md", "docs/README.md", "docs/readme.md")
_NPM_COMMAND_RE = re.compile(r"(?<![\w-])npm\s+(install|i|ci|start|test|run\s+[\w:.-]+)\b")
_FILE_COMMAND_RE = re.compile(r"(?<![\w-])(node|python3?|nodemon)\s+((?:\./)?[\w./-]+\.(?:m?js|cjs|py))\b")
# Round 5o: `python -m src.main` - a README's start command for a file that imports its own package
_PY_MODULE_COMMAND_RE = re.compile(r"(?<![\w-])python3?\s+-m\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\b")


def module_file(root: Any, module: str) -> Optional[str]:
    """Round 5o: the file `python -m <module>` runs (a/b.py, or a/b/__main__.py), relative to the workspace, or None."""
    base = "/".join(str(module).split("."))
    for rel in (f"{base}.py", f"{base}/__main__.py"):
        if (Path(root) / rel).is_file():
            return rel
    return None


def python_command(root: Any, entry: str) -> str:
    """
    Round 5o: the command that starts a Python file the way it can work. A file in a folder that imports that folder as a
    package (`from src.multiplayer_server import ...` in src/main.py) is started as a module from the workspace:
    `python -m src.main`; `python src/main.py` puts src/ itself on the import path and stops with "No module named 'src'".
    2026-11-20 11:31-11:44 the run check started `python src/main.py` six times and refused W2's task with that import
    error each time, while W2's own `python -m src.main` had got past it to the real errors.
    """
    parts = PurePosixPath(str(entry)).parts
    if len(parts) > 1 and str(entry).endswith(".py"):
        top = parts[0]
        source = _read(Path(root) / entry)
        if re.search(rf"^\s*(?:from\s+{re.escape(top)}\.[\w.]+\s+import|import\s+{re.escape(top)}\.)", source, re.MULTILINE):
            module = ".".join(parts[:-1] + (PurePosixPath(parts[-1]).stem,))
            if PurePosixPath(parts[-1]).stem == "__main__":
                module = ".".join(parts[:-1])
            return f"python -m {module}"
    return f"python {shlex.quote(str(entry))}"
_MISSING_TOOL_RE = re.compile(r"^(?:/bin/)?(?:ba|da|z)?sh: (?:\d+: )?(?:node|npm|python3?|nodemon): (?:command )?not found",
                              re.MULTILINE)
_ADDRESS_IN_USE_RE = re.compile(r"EADDRINUSE|address already in use|Address already in use", re.IGNORECASE)


def is_program_run_task(description: Optional[str]) -> bool:
    """True for a task that says to run / start / launch the server, app, program or game (Round 4g: not in the framework's
    notes of the text)."""
    from src.utils.task_files import strip_framework_notes
    return bool(description) and bool(_RUN_TASK_RE.search(strip_framework_notes(description)))


def _read(path: Path) -> str:
    try:
        if path.is_file() and path.stat().st_size <= MAX_SOURCE_BYTES:
            return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    return ""


def _project_files(root: Path, suffixes: Tuple[str, ...]) -> List[str]:
    found = []
    try:
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if set(part.lower() for part in rel.parts[:-1]) & _SKIP_DIRS or not path.is_file():
                continue
            if path.suffix.lower() in suffixes:
                found.append(rel.as_posix())
            if len(found) >= 300:
                break
    except (OSError, ValueError):
        pass
    return found


def _package(root: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads((root / "package.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, UnicodeDecodeError):
        return None


def readme_files(root: Path) -> List[str]:
    return [name for name in _README_NAMES if (Path(root) / name).is_file()]


def _readme_commands(root: Path) -> List[Tuple[str, str]]:
    """(readme, command) pairs: npm commands and `node|python <file>` commands the READMEs tell the user to run."""
    commands: List[Tuple[str, str]] = []
    for readme in readme_files(root):
        text = _read(Path(root) / readme)
        for match in _NPM_COMMAND_RE.finditer(text):
            command = "npm " + " ".join(match.group(1).split())
            if (readme, command) not in commands:
                commands.append((readme, command))
        for match in _FILE_COMMAND_RE.finditer(text):
            command = f"{match.group(1)} {match.group(2)}"
            if (readme, command) not in commands:
                commands.append((readme, command))
        for match in _PY_MODULE_COMMAND_RE.finditer(text):  # Round 5o
            if match.group(1).split(".")[0] in ("pytest", "pip", "venv", "http", "unittest", "py_compile", "json"):
                continue
            command = f"python -m {match.group(1)}"
            if (readme, command) not in commands:
                commands.append((readme, command))
    return commands


def _is_server_source(rel: str, source: str) -> bool:
    if rel.lower().endswith(".py"):
        return bool(_PY_SERVER_RE.search(source) or (_PY_LISTEN_RE.search(source) and _PY_SOCKET_RE.search(source)))
    return bool(_JS_SERVER_RE.search(source))


def is_server_source(rel: str, source: str) -> bool:
    """Round 5i: True when a JavaScript or Python file holds code that starts a server (the run check's own rule)."""
    try:
        return _is_server_source(str(rel or ""), source or "")
    except Exception:
        return False


def _server_files(root: Path) -> List[str]:
    files = []
    for rel in _project_files(root, (".js", ".mjs", ".cjs", ".py")):
        if PurePosixPath(rel).name.lower().startswith("test") or ".test." in rel or ".spec." in rel:
            continue
        if _is_server_source(rel, _read(root / rel)):
            files.append(rel)
    return files


def server_entry(workspace: Any) -> Optional[Tuple[str, str]]:
    """
    (command, entry file) that starts the project's server, or None (no server code). The order: the "start" script of
    package.json (when it runs a file with server code), a README command `node|python <file>` for a server file, then a
    server file named server.js / app.js / index.js / main.js / ... (the shortest path first).
    """
    try:
        root = Path(workspace).resolve()
        servers = _server_files(root)
        package = _package(root)
        script = str(((package or {}).get("scripts") or {}).get("start") or "").strip()
        if script:
            named = _FILE_COMMAND_RE.search(script)
            if named and named.group(2).lstrip("./") in servers:
                return "npm start", named.group(2).lstrip("./")
            # Round 5d: the start command of a project with a page IS what its user runs, whatever its file holds
            # (2026-11-11: "start": "node src/network_server.js" - a file that defines a class and ends)
            if named and (root / named.group(2).lstrip("./")).is_file() and html_pages(root):
                return "npm start", named.group(2).lstrip("./")
        if not servers:
            # Round 5e: a Flask app nothing starts (2026-11-11 16:41-17:35: app/server.py without app.run / socketio.run)
            unstarted = sorted((rel for rel in _project_files(root, (".py",)) if _PY_APP_RE.search(_read(root / rel))
                                and not PurePosixPath(rel).name.lower().startswith(("test", "conftest"))),
                               key=lambda rel: (PurePosixPath(rel).name not in _ENTRY_NAMES, rel.count("/"), rel))
            if unstarted and html_pages(root):
                return python_command(root, unstarted[0]), unstarted[0]
            return None
        for _readme, command in _readme_commands(root):
            parts = command.split()
            if parts[0] in ("python", "python3") and parts[1] == "-m":  # Round 5o
                rel = module_file(root, parts[2])
                if rel in servers:
                    return f"python -m {parts[2]}", rel
                continue
            if parts[0] in ("node", "python", "python3") and parts[1].lstrip("./") in servers:
                rel = parts[1].lstrip("./")
                return ("node " + rel if parts[0] == "node" else python_command(root, rel)), rel
        named = [rel for rel in servers if PurePosixPath(rel).name in _ENTRY_NAMES]
        candidates = sorted(named or servers, key=lambda rel: (rel.count("/"), _ENTRY_NAMES.index(PurePosixPath(rel).name)
                                                               if PurePosixPath(rel).name in _ENTRY_NAMES else 99, rel))
        entry = candidates[0]
        return (python_command(root, entry) if entry.endswith(".py") else f"node {shlex.quote(entry)}"), entry
    except Exception as err:
        logger.debug(f"server_entry failed: {err}")
        return None


_CONFIG_PORT_RE = re.compile(r"\bport\s*:\s*(?:process\.env\.\w+\s*(?:\|\||\?\?)\s*)?(\d{2,5})\b", re.IGNORECASE)
_RELATIVE_REQUIRE_RE = re.compile(r"""require\(\s*['"](\.{1,2}/[^'"]+)['"]\s*\)""")


def server_port(workspace: Any, entry: str) -> Optional[int]:
    """The port the entry file listens on, read from its source (PORT = 3000, .listen(3000), port=8000) - Round 4f: or
    from a config file it requires (`port: 3000` in config/server.config.js) - or None."""
    root = Path(workspace)
    source = _read(root / entry)
    for pattern in (_PY_PORT_RES if str(entry).lower().endswith(".py") else _PORT_RES):
        match = pattern.search(source)
        if match:
            port = int(match.group(1))
            if 1 <= port <= 65535:
                return port
    inline = _CONFIG_PORT_RE.search(source)  # `const config = { port: 3000 };` in the entry itself
    if inline and 1 <= int(inline.group(1)) <= 65535:
        return int(inline.group(1))
    for spec in _RELATIVE_REQUIRE_RE.findall(source):
        target = (root / entry).parent / spec
        for candidate in (target, target.with_name(target.name + ".js"), target.with_name(target.name + ".json")):
            text = _read(candidate) if candidate.suffix in (".js", ".json", ".cjs", ".mjs") else ""
            match = _CONFIG_PORT_RE.search(text) or re.search(r'"port"\s*:\s*(\d{2,5})', text)
            if match and 1 <= int(match.group(1)) <= 65535:
                return int(match.group(1))
    return None


def uncalled_start_functions(source: str) -> List[Tuple[str, int]]:
    """
    (name, line) of the top-level JavaScript functions that start the server (.listen(), directly or by calling such a
    function) and that nothing in the file uses - no call, no export, no reference outside their own body.
    """
    try:
        from src.utils.code_map import _blank_strings_and_comments, _top_level_function_bodies
        bodies = _top_level_function_bodies(source)
        starters = {name for name, (_line, body) in bodies.items() if re.search(r"\.listen\s*\(", body)}
        for _round in range(3):
            more = {name for name, (_line, body) in bodies.items() if name not in starters
                    and any(re.search(r"(?<![\w.$])" + re.escape(s) + r"\s*\(", body) for s in starters)}
            if not more:
                break
            starters |= more
        clean = _blank_strings_and_comments(source)
        uncalled = []
        for name in starters:
            line, body = bodies[name]
            body_at = clean.find(body)
            span = (body_at, body_at + len(body)) if body_at >= 0 else (-1, -1)
            used = False
            for match in re.finditer(r"(?<![\w.$])" + re.escape(name) + r"(?![\w$])", clean):
                if span[0] <= match.start() < span[1]:
                    continue  # inside its own body
                before = clean[max(0, match.start() - 12):match.start()]
                if re.search(r"(?:\bfunction|\bconst|\blet|\bvar)\s+$", before):
                    continue  # its definition
                used = True
                break
            if not used:
                uncalled.append((name, line))
        return sorted(uncalled, key=lambda item: item[1])
    except Exception as err:
        logger.debug(f"uncalled_start_functions failed: {err}")
        return []


def html_pages(workspace: Any) -> List[str]:
    return _project_files(Path(workspace).resolve(), (".html", ".htm"))


def _dechunked(body: str) -> str:
    """The data of a chunked HTTP body (as far as it was read)."""
    data, rest = [], body
    while rest:
        size_line, sep, rest = rest.partition("\r\n")
        try:
            size = int(size_line.split(";")[0].strip() or "0", 16)
        except ValueError:
            break
        if not sep or size == 0:
            break
        data.append(rest[:size])
        rest = rest[size + 2:]
    return "".join(data)


# Round 5r: the probe's answer when the server ACCEPTED the connection and then sent nothing at all for
# HTTP_PROBE_TIMEOUT_SECONDS (a Node `http.createServer()` without a request handler: the connection stays open, no answer).
SILENT_ANSWER: Tuple[int, str, str] = (-1, "", "")


async def _http_probe(port: int, path: str = "/") -> Optional[Tuple[int, str, str]]:
    """(status, content type, first characters of the body) of GET http://127.0.0.1:port/ (Round 5w: or `path`), or
    None if nothing answered.
    Round 5i: an answer that is not HTTP at all (a raw socket server's JSON) is (0, '', its first characters) - until then it
    was None, "nothing answered", and the run check passed a server no browser can open.
    Round 5r: a server that accepts the connection and sends NOTHING is SILENT_ANSWER (-1, '', ''), not None: 2026-11-28
    public/server/server.js listened on 3000 with `http.createServer()` and no request handler, the request hung, and the
    run check said nothing. None stays for 'could not connect'."""
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), HTTP_PROBE_TIMEOUT_SECONDS)
    except (OSError, asyncio.TimeoutError):
        return None
    try:
        try:
            writer.write(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode())
            await writer.drain()
        except OSError:
            pass  # Round 5i: a socket server may have sent its answer and closed before the request was written
        data = b""
        while len(data) < 4096:
            try:
                chunk = await asyncio.wait_for(reader.read(4096), HTTP_PROBE_TIMEOUT_SECONDS)
            except asyncio.TimeoutError:
                if not data:
                    return SILENT_ANSWER  # Round 5r: connected, and not one byte came back
                break  # Round 5i: what was sent before the server went quiet is its answer (a socket server keeps it open)
            except OSError:
                if not data:
                    return None
                break
            if not chunk:
                break
            data += chunk
        text = data.decode("utf-8", errors="replace")
        head, _, body = text.partition("\r\n\r\n")
        lines = head.split("\r\n")
        if any(line.lower().replace(" ", "") == "transfer-encoding:chunked" for line in lines[1:]):
            body = _dechunked(body)
        status_match = re.match(r"HTTP/\d(?:\.\d)?\s+(\d{3})", lines[0] if lines else "")
        if not status_match:
            shown = " ".join(text.split())[:80]
            return (0, "", shown) if shown else None
        content_type = next((line.split(":", 1)[1].strip() for line in lines[1:]
                             if line.lower().startswith("content-type:")), "")
        return int(status_match.group(1)), content_type, " ".join(body.split())[:80]
    except (OSError, asyncio.TimeoutError, ValueError):
        return None
    finally:
        try:
            writer.close()
        except Exception:
            pass


_STYLESHEET_RE = re.compile(r"""<link\b(?=[^>]*\brel\s*=\s*["']?stylesheet)[^>]*\bhref\s*=\s*(["'])(.*?)\1""", re.IGNORECASE)


def served_page(root: Any, pages: List[str], body_start: str) -> Optional[str]:
    """Round 5w: the page of the project the server sent for GET / (its text starts like the answer), else None."""
    wanted = " ".join(str(body_start or "").split())[:60]
    if not wanted:
        return None
    for page in pages:
        if " ".join(_read(Path(root) / page).split()).startswith(wanted):
            return page
    return None


# Round 6e: the local files a page's module script imports - `import ... from '/src/snake.js'`, `import './x.js'`,
# `export ... from '...'`, `import('...')`. A bare name ('ws', 'react') is a package, not a file the server sends.
_IMPORT_SPEC_RE = re.compile(
    r"""(?:^|[;\n}])\s*(?:import|export)\s+(?:[\w$*{}\s,]+?\s+from\s+)?(["'])([^"'\n]+)\1"""
    r"""|\bimport\s*\(\s*(["'])([^"'\n]+)\3\s*\)""")
_LOCAL_IMPORT_RE = re.compile(r"^(?:/|\./|\.\./)")
PAGE_ASSETS_MAX = 8


def _project_file(root: Path, page_dir: Path, local: str, base: Optional[Path] = None) -> Optional[Path]:
    """The project's file behind an address a page or a script uses (None when the project has none)."""
    if local.startswith("/"):
        candidates = [page_dir / local.lstrip("/"), root / "public" / local.lstrip("/"), root / local.lstrip("/")]
    else:
        candidates = [(base or page_dir) / local]
    return next((candidate for candidate in candidates if candidate.is_file()), None)


def script_imports(text: str) -> List[str]:
    """Round 6e: the local addresses a JavaScript module imports, in order (comments left out)."""
    code = re.sub(r"/\*.*?\*/", " ", str(text or ""), flags=re.DOTALL)
    code = re.sub(r"(?m)^\s*//.*$", "", code)
    found: List[str] = []
    for match in _IMPORT_SPEC_RE.finditer(code):
        spec = (match.group(2) or match.group(4) or "").strip()
        if spec and _LOCAL_IMPORT_RE.match(spec) and spec not in found:
            found.append(spec)
    return found


def page_asset_paths(root: Any, page: str) -> List[Tuple[str, str]]:
    """
    Round 5w: (the address as the page writes it, the path a browser asks the server for) of the local <script src> and
    stylesheet files of `page` that the project has, when the server sends the page for GET /. A browser resolves them against the PAGE's address,
    not the page's folder in the project: 2026-12-01 src/ui/index.html loaded `../client/client.js`, the server sent
    src/ui/ for GET / - so the browser asked for /client/client.js, which the server did not have (404), and the game
    could not run, while every file existed.

    Round 6e: also the files those scripts IMPORT (ES modules, followed further), resolved against the SCRIPT's address,
    as '<address> (imported by <file>)'. 2026-12-02 public/client.js (sent at /client.js) imported '/src/snake.js'; the
    server sent only public/, so the browser got 404 for /src/snake.js, the module did not run at all and "Start Game"
    did nothing - while the page and client.js were both sent and the run check passed.
    """
    from urllib.parse import urljoin, urlsplit
    from src.utils.product_check import _SCRIPT_TAG_RE
    root_path = Path(root)
    text = _read(root_path / page)
    page_dir = (root_path / page).parent
    specs = [m.group(3) for m in _SCRIPT_TAG_RE.finditer(text)] + [m.group(2) for m in _STYLESHEET_RE.finditer(text)]
    found: List[Tuple[str, str]] = []
    scripts: List[Tuple[Path, str]] = []   # (the project's file, the address the browser asks for)

    def url_path(address: str, base: str = "http://localhost/") -> str:
        parts = urlsplit(urljoin(base, address))
        return parts.path + (f"?{parts.query}" if parts.query else "")

    for spec in specs:
        spec = spec.split("#")[0].strip()
        if not spec or re.match(r"^(?:[a-z][a-z0-9+.-]*:|//)", spec, re.IGNORECASE) or "{" in spec or "$" in spec:
            continue  # another site, data: / javascript:, or a template
        file = _project_file(root_path, page_dir, spec.split("?")[0])
        if file is None:
            continue  # a file the project does not have: its own problem (project_links_check), not the server's
        path = url_path(spec)
        if path and (spec, path) not in found:
            found.append((spec, path))
            if file.suffix.lower() in (".js", ".mjs"):
                scripts.append((file, path))

    seen_files = {file for file, _ in scripts}
    while scripts and len(found) < PAGE_ASSETS_MAX:
        file, address = scripts.pop(0)
        for spec in script_imports(_read(file)):
            target = _project_file(root_path, page_dir, spec.split("?")[0], base=file.parent)
            if target is None:
                continue  # the project has no such file: project_links_check's finding
            path = url_path(spec, f"http://localhost{address}")
            try:
                importer = file.relative_to(root_path).as_posix()
            except ValueError:
                importer = file.name
            label = f"{spec} (imported by {importer})"
            if path and all(path != known for _, known in found):
                found.append((label, path))
                if target not in seen_files and target.suffix.lower() in (".js", ".mjs"):
                    seen_files.add(target)
                    scripts.append((target, path))
            if len(found) >= PAGE_ASSETS_MAX:
                break
    return found[:PAGE_ASSETS_MAX]


async def missing_page_assets(port: int, root: Any, page: str) -> List[Tuple[str, str, Optional[int]]]:
    """Round 5w: (address in the page, path asked for, status or None) of the page's files the server does not send."""
    missing: List[Tuple[str, str, Optional[int]]] = []
    for spec, path in page_asset_paths(root, page):
        answer = await _http_probe(port, path)
        if answer is not None and answer[0] >= 400:  # an HTTP error; nothing / a stopped server / a redirect: not judged
            missing.append((spec, path, answer[0]))
    return missing


def page_assets_problem(port: int, page: str, missing: List[Tuple[str, str, Optional[int]]], root: Any = None,
                        entry: Optional[str] = None) -> Optional[str]:
    """Round 5w: the problem of a page whose script / style files the server does not send (None when it sends all)."""
    if not missing:
        return None
    listed = "; ".join(f"`{spec}` - the browser asks for {path}, and the server answers {status}"
                       for spec, path, status in missing[:4])
    first = missing[0][1]
    top = "/" + first.lstrip("/").split("/")[0] if first.count("/") > 1 else ""
    source = _read(Path(root) / entry) if (root and entry) else ""
    example = ""
    if top and "express" in source:
        example = (f" (with express, e.g. `app.use('{top}', express.static(path.join(__dirname, '..', '{top.strip('/')}')))`"
                   " - the folder's path seen from the server file)")
    imports_note = ""
    if any("(imported by " in spec for spec, _, _ in missing):
        # Round 6e: a module's import is resolved against the SCRIPT's address; one missing import stops the whole module
        imports_note = (" An `import` in a module script is resolved against the SCRIPT's address, and one import the "
                        "browser cannot load stops the WHOLE module: none of its code runs (its buttons do nothing).")
    return (f"the server runs and sends the page {page} for GET /, but not the files the page loads: {listed}. A browser "
            f"resolves these addresses against the page's ADDRESS (http://localhost:{port}/), not against the page's "
            f"folder in the project, so the page loads without them and the game does not run.{imports_note}"
            + (flask_folder_cause(root, entry) if any(status == 404 for _, _, status in missing) else "")  # Round 6f
            + " Make the server send each "
            f"file at the address the browser asks for{example}, or keep the page's files in the folder the server sends "
            "and load them with addresses from there. Check it with `curl -s -o /dev/null -w '%{http_code}' "
            f"http://localhost:{port}{first}` after starting the server with command_executor (' &' at the end).")


def _tail(text: str, lines: int = 8) -> str:
    kept = [line.rstrip() for line in str(text or "").strip().splitlines() if line.strip()][-lines:]
    return "\n".join(kept)


_ERROR_LINE_RE = re.compile(r"^\s*(?:[A-Z]\w*(?:Error|Exception)|Error)\b[^\n]*")
_LOCATION_LINE_RE = re.compile(r"^(?:\S*/)?[\w./-]+\.(?:m?js|cjs|py):\d+\s*$")


# Round 5j: causes the framework can name from the output. 2026-11-19 14:10-14:16 server/server.py ran
# `socketio.run(app, debug=True, ...)` after `os.chdir(...)`: Werkzeug's reloader ("Restarting with stat") started the script
# again by its relative path from the new folder - "can't open file 'server/server/server.py'" (and with `cd server &&
# python server.py`, "can't open file 'server.py'"). W1 and W2 tried five other changes first.
_RELOADER_RE = re.compile(r"Restarting with (?:stat|watchdog|inotify)")
_CANT_OPEN_RE = re.compile(r"can't open file '([^']+)'")


def known_cause_hint(output: str) -> str:
    """The cause of a known start failure, as a sentence starting with a newline, or ''."""
    text = str(output or "")
    if _RELOADER_RE.search(text) and _CANT_OPEN_RE.search(text):
        missing = _CANT_OPEN_RE.search(text).group(1)
        return ("\nCause: the server started, then Flask's debug RELOADER (debug=True: \"Restarting with stat\") started the "
                f"script again by its relative path - from a different working folder, so '{missing}' is not found. The "
                "program changes its working folder (os.chdir) or is started from another folder. Start it without the "
                "reloader - `socketio.run(app, ..., debug=False)` or `app.run(..., use_reloader=False)` - and do not "
                "os.chdir: build file paths from `os.path.dirname(os.path.abspath(__file__))` instead. Start it from the "
                "workspace: `python server/server.py`.")
    return ""


def error_excerpt(output: str, root: Any = None) -> str:
    """The error of a crashed program: Node's 'file:line / code / ^' block and the error line (or Python's last traceback
    lines), with workspace paths made relative; the output's last lines when no error line is found."""
    lines = [line.rstrip() for line in str(output or "").splitlines()]
    prefix = (str(Path(root).resolve()) + "/") if root else None
    shown: List[str] = []
    for index, line in enumerate(lines):
        if _ERROR_LINE_RE.match(line):
            start = index
            for back in range(index - 1, max(-1, index - 6), -1):
                if _LOCATION_LINE_RE.match(lines[back].strip()) or lines[back].lstrip().startswith("File \""):
                    start = back
                    break
            shown = [l for l in lines[start:index + 1] if l.strip()]
            following = next((l for l in lines[index + 1:index + 4] if l.strip().startswith("at ")), None)
            if following:
                shown.append(following)
            break
    text = "\n".join(shown) if shown else _tail(output)
    return text.replace(prefix, "") if prefix else text


# Round 5r: an HTTP server (not a raw socket or WebSocket-only server) - the servers whose silence for GET / is a defect
_JS_HTTP_SERVER_RE = re.compile(r"\bcreateServer\s*\(|\bexpress\s*\(\s*\)|\bfastify\s*\(|\bnew\s+Koa\s*\(|"
                                r"\bnew\s+(?:https?\.)?Server\s*\(")
_PY_HTTP_SERVER_RE = re.compile(r"\b(?:Threading|Forking)?HTTPServer\s*\(|\bFlask\s*\(|\bFastAPI\s*\(|\bapp\.run\s*\(|"
                                r"\buvicorn\.run\s*\(|\bweb\.run_app\s*\(|\bmake_server\s*\(|\bsocketio\.run\s*\(")
_EMPTY_CREATE_SERVER_RE = re.compile(r"\b(?:https?\s*\.\s*)?createServer\s*\(\s*\)")
_REQUEST_LISTENER_RE = re.compile(r"""\.on\s*\(\s*['"`]request['"`]""")
_HANDLER_CREATE_SERVER_RE = re.compile(r"\bcreateServer\s*\(\s*[^)\s]")
_JS_START_BLOCK_RE = re.compile(r"\bif\s*\(\s*require\.main\s*===?\s*module\s*\)")


def is_http_server_source(rel: str, source: str) -> bool:
    """Round 5r: True when the file makes an HTTP server (Node http/https/express/..., Python http.server/Flask/...)."""
    text = str(source or "")
    if str(rel or "").lower().endswith(".py"):
        return bool(_PY_HTTP_SERVER_RE.search(text))
    return bool(_JS_HTTP_SERVER_RE.search(text))


def silent_server_cause(source: str) -> str:
    """
    Round 5r: why a Node server accepts a connection and never answers, read from its source (a sentence starting with a
    space, or ''): an `http.createServer()` without a request handler and no `.on('request', ...)`; and the function
    that does build a server WITH a handler, when the start block never calls it. 2026-11-28 public/server/server.js:
    createServer() (line 51) answered GET / with index.html, but the `if (require.main === module)` block made its own
    `http.createServer()` and listened on that.
    """
    try:
        from src.utils.code_map import _blank_strings_and_comments, _top_level_function_bodies
        text = str(source or "")
        clean = _blank_strings_and_comments(text)
        empties = [clean.count("\n", 0, m.start()) + 1 for m in _EMPTY_CREATE_SERVER_RE.finditer(clean)]
        if not empties or _REQUEST_LISTENER_RE.search(text):
            return ""
        start = _JS_START_BLOCK_RE.search(clean)
        start_line = clean.count("\n", 0, start.start()) + 1 if start else None
        empty_line = next((line for line in empties if start_line and line >= start_line), empties[-1])
        cause = (f" The HTTP server is made with `http.createServer()` WITHOUT a request handler (line {empty_line}) and "
                 "nothing adds one with `server.on('request', ...)`: Node accepts the connection and never answers it "
                 "(a WebSocket server attached to it answers only WebSocket upgrades, not GET /).")
        bodies = _top_level_function_bodies(text)
        handlers = sorted(((line, name) for name, (line, body) in bodies.items() if _HANDLER_CREATE_SERVER_RE.search(body)))
        if handlers:
            line, name = handlers[0]
            start_text = clean[start.start():] if start else ""
            if not re.search(r"(?<![\w.$])" + re.escape(name) + r"\s*\(", start_text):
                cause += (f" `{name}()` (line {line}) DOES make a server with a request handler"
                          + (f", but the start block (line {start_line}) never calls it" if start_line else
                             ", but nothing that starts the program calls it")
                          + f": make the start block listen on the server `{name}()` creates instead of a new "
                          "`http.createServer()`.")
        return cause
    except Exception as err:
        logger.debug(f"silent_server_cause failed: {err}")
        return ""


# Round 6f: a folder Flask takes from the app module's folder - send_from_directory(dir, ...), static_folder=, template_folder=
_FLASK_FOLDER_RE = re.compile(r"""\b(send_from_directory\s*\(|static_folder\s*=|template_folder\s*=)\s*(['"])([^'"\n]+)\2""")


def flask_folder_cause(root: Any, entry: Optional[str]) -> str:
    """
    Round 6f: why a Flask server whose route exists answers 404 - a sentence starting with a space, or ''. Flask takes a
    RELATIVE folder of `send_from_directory('public', ...)`, `static_folder=` / `template_folder=` from the folder of the
    app's module (`Flask(__name__)`), not from the folder the program is started in. 2026-12-02 18:44-19:12 server/server.py
    had `@app.route('/')` with `send_from_directory('public', 'index.html')`: Flask looked in server/public/, the page was in
    public/ - GET / answered 404 for half an hour, three workers' tasks were refused 24 times for it ("answers 404 instead
    of the page"), and all three were escalated as stuck, the last to the user.
    """
    try:
        if not root or not entry or not str(entry).lower().endswith(".py"):
            return ""
        root_path = Path(root)
        app_file = root_path / entry
        source = _read(app_file)
        if "Flask(" not in source:
            return ""
        app_dir = app_file.parent
        for match in _FLASK_FOLDER_RE.finditer(source):
            folder = match.group(3).strip()
            if not folder or os.path.isabs(folder) or folder.startswith("~"):
                continue
            if (app_dir / folder).exists() or not (root_path / folder).is_dir():
                continue  # it is where Flask looks, or the project has no such folder at all
            line = source.count("\n", 0, match.start()) + 1
            call = match.group(1).replace(" ", "").rstrip("(=")
            shown = (f"`send_from_directory('{folder}', ...)`" if call == "send_from_directory"
                     else f"`{call}='{folder}'`")
            app_rel = app_dir.relative_to(root_path).as_posix() if app_dir != root_path else "."
            target = os.path.relpath(root_path / folder, app_dir).replace(os.sep, "/")
            parts = ", ".join(f"'{part}'" for part in target.split("/"))
            return (f" {shown} in {entry} (line {line}) looks in {app_rel}/{folder}/: Flask takes a relative folder from the "
                    f"folder of the app's module (`Flask(__name__)` in {app_rel}/), NOT from the folder the program is "
                    f"started in - and {app_rel}/{folder}/ does not exist; the files are in {folder}/. Build the folder from "
                    f"the file's own place: `FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), {parts})` "
                    f"and use `FOLDER` instead of '{folder}'.")
    except Exception as err:
        logger.debug(f"flask_folder_cause failed: {err}")
    return ""


def _page_problem(probe: Optional[Tuple[int, str, str]], port: Optional[int], pages: List[str], output: str = "",
                  root: Any = None, entry: Optional[str] = None) -> Optional[str]:
    """The problem of a server's answer to GET / in a project with pages (None for a page, or when nothing answered).
    'output' is what the server printed while it ran (its error for the request, if it had one).
    Round 5r: 'entry' is the file the program starts; an HTTP server in it that accepts the connection and sends nothing
    (SILENT_ANSWER) is named - for any other server (a raw socket or WebSocket-only server, an unknown entry) silence is
    'nothing answered', as before."""
    if probe is None:
        return None
    status, content_type, body = probe
    if status == SILENT_ANSWER[0]:
        source = _read(Path(root) / entry) if (root and entry) else ""
        if not source or not is_http_server_source(entry, source):
            return None
        cause = silent_server_cause(source) if not str(entry).lower().endswith(".py") else ""
        return (f"the server runs, but http://localhost:{port}/ never answers: it accepts the connection and sends NOTHING "
                f"for {HTTP_PROBE_TIMEOUT_SECONDS:g} s, so a player who opens the address waits on a page that never loads "
                f"({', '.join(pages[:2])}).{cause}"
                + ("" if cause else " Every request needs an answer: the server that listens must send the page for GET / "
                   "(and the .js / .css files it loads) with `res.end(...)` / a response.")
                + f" Check it with `curl -s -m 3 http://localhost:{port}/` after starting the server with command_executor "
                "(' &' at the end).")
    if status == 200 and "html" in content_type.lower() and not body.strip():
        # Round 5n: 2026-11-19 19:50 server.py sent "200 text/html" and then `self.wfile.write(f.read())` raised TypeError
        # (a str, not bytes): the browser got an empty page, and the run check said "sends the page for GET /"
        error = error_excerpt(output, root) if _ERROR_LINE_RE.search(str(output or "")) or \
            re.search(r"^\s*[A-Z]\w*(?:Error|Exception)\b", str(output or ""), re.MULTILINE) else ""
        hint = ""
        if "bytes-like object is required" in str(output or ""):
            hint = ("\nIn Python, `self.wfile.write()` takes BYTES: open the file with 'rb' (`with open(path, 'rb') as f: "
                    "self.wfile.write(f.read())`) or write `text.encode()`; build the path from "
                    "`os.path.dirname(os.path.abspath(__file__))`, not from the working folder.")
        return (f"the server runs, but http://localhost:{port}/ answers 200 with an EMPTY page: the request handler failed "
                f"after it had sent the headers, so a player who opens the address sees a blank page instead of "
                f"{', '.join(pages[:2])}."
                + (f"\nThe server's error for that request:\n{error}" if error else
                   " Run the server with command_executor (' &' at the end), open the page with `curl -s "
                   f"http://localhost:{port}/`, and read the server's output (.te_background log) for the error.")
                + hint)
    if status == 200 and "html" in content_type.lower():
        return None
    if status == 0:  # Round 5i
        return (f"the server runs, but http://localhost:{port}/ does not answer HTTP - it sent '{body}' to the browser's "
                f"GET request, so a player who opens the address sees an error instead of the page {', '.join(pages[:2])}. "
                "A browser speaks only HTTP (and WebSocket, which starts as an HTTP request): the server on this port must "
                "be an HTTP server that sends the page for GET / and the .js / .css files it loads (Python: "
                "http.server.ThreadingHTTPServer with a SimpleHTTPRequestHandler subclass; Node: http.createServer or "
                "express). A raw socket server that writes JSON lines cannot be opened in a browser.")
    cause = flask_folder_cause(root, entry) if status == 404 else ""   # Round 6f
    return (f"the server runs, but http://localhost:{port}/ answers {status} ({content_type or 'no content type'}: "
            f"'{body}') instead of the page {', '.join(pages[:2])}: a player who opens the address sees no game."
            + (cause or " Make the server send the page for GET / (and the .js / .css files the page loads, with their "
                        "content types)."))


_PORT_IN_USE_RE = re.compile(r"EADDRINUSE[^\n]*?:(\d{2,5})\b|address already in use[^\n]*?:(\d{2,5})\b", re.IGNORECASE)


def _port_from_output(output: str) -> Optional[int]:
    match = _PORT_IN_USE_RE.search(str(output or ""))
    if not match:
        return None
    port = int(match.group(1) or match.group(2))
    return port if 1 <= port <= 65535 else None


def port_owner_in_workspace(port: int, root: Any) -> bool:
    """
    Round 4f: True when the process listening on this TCP port runs in the workspace (its working folder is inside it) -
    a server the project's workers started. Linux /proc only; False elsewhere or when it cannot be read.
    """
    return port_owner_pid(port, root) is not None


def port_owner_pid(port: int, root: Any) -> Optional[int]:
    """Round 5i: the pid of the process listening on this TCP port when it runs in the workspace (port_owner_in_workspace),
    else None. Linux /proc only."""
    try:
        proc = Path("/proc")
        if not (proc / "net" / "tcp").exists():
            return None
        inodes = set()
        for table in ("tcp", "tcp6"):
            try:
                lines = (proc / "net" / table).read_text().splitlines()[1:]
            except OSError:
                continue
            for line in lines:
                fields = line.split()
                if len(fields) > 9 and fields[3] == "0A" and int(fields[1].rsplit(":", 1)[1], 16) == int(port):
                    inodes.add(fields[9])
        if not inodes:
            return None
        workspace = Path(root).resolve()
        wanted = {f"socket:[{inode}]" for inode in inodes}
        for pid_dir in proc.iterdir():
            if not pid_dir.name.isdigit():
                continue
            try:
                fds = list((pid_dir / "fd").iterdir())
            except OSError:
                continue
            for fd in fds:
                try:
                    if os.readlink(fd) in wanted:
                        cwd = Path(os.readlink(pid_dir / "cwd")).resolve()
                        return int(pid_dir.name) if (cwd == workspace or workspace in cwd.parents) else None
                except OSError:
                    continue
        return None
    except Exception as err:
        logger.debug(f"port_owner_pid({port}) failed: {err}")
        return None


# --------------------------------------------------------------------------------------------------------------------------
# Round 5i: the port before the check, and a copy of the server that runs OLD code
# --------------------------------------------------------------------------------------------------------------------------
# 2026-11-17 (WiFi_Snake_Multiplayer): W3 started `python server/server.py &` at 19:24, a raw socket server. W1 then rewrote
# the server (an HTTP server AND a socket server, both on port 8080) - every later start crashed with "OSError: [Errno 98]
# Address already in use": the old copy still held the port, and the new code bound its own port twice. The run check read
# "address already in use" as "another copy runs" and judged nothing, so neither the stale copy nor the self-inflicted crash
# was ever named. The framework marks the shells it starts (TE_SANDBOX=1, src/tools/sandbox_runner.py) and stops only
# such a copy, only when it started before the project's files last changed.
STALE_COPY_MARGIN_SECONDS = 1.0
STOP_WAIT_SECONDS = 3.0
_PROGRAM_SUFFIXES = (".py", ".js", ".mjs", ".cjs", ".html", ".htm", ".css", ".json")


def port_open(port: Optional[int]) -> bool:
    """True when something accepts TCP connections on 127.0.0.1:port right now."""
    if not port:
        return False
    import socket
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.5):
            return True
    except OSError:
        return False


def process_start_time(pid: int) -> Optional[float]:
    """The time (epoch seconds) a process started, from /proc; None when it cannot be read."""
    try:
        stat = Path(f"/proc/{int(pid)}/stat").read_text()
        fields = stat[stat.rfind(")") + 2:].split()
        ticks = int(fields[19])  # field 22, starttime (clock ticks after boot)
        boot = next(int(line.split()[1]) for line in Path("/proc/stat").read_text().splitlines()
                    if line.startswith("btime"))
        return boot + ticks / os.sysconf("SC_CLK_TCK")
    except Exception:
        return None


def started_by_framework(pid: int) -> bool:
    """True when the process runs with the environment of the framework's agent shells (TE_SANDBOX=1)."""
    try:
        return b"\x00TE_SANDBOX=1\x00" in b"\x00" + Path(f"/proc/{int(pid)}/environ").read_bytes()
    except OSError:
        return False


def newest_program_change(workspace: Any) -> float:
    """The newest modification time of the project's program files (tests and .te_background left out), or 0."""
    root = Path(workspace).resolve()
    newest = 0.0
    for rel in _project_files(root, _PROGRAM_SUFFIXES):
        try:
            newest = max(newest, (root / rel).stat().st_mtime)
        except OSError:
            continue
    return newest


async def stop_stale_copy(port: Optional[int], workspace: Any) -> Optional[str]:
    """
    Stops the copy of the project's program that holds this port when the framework started it and it started BEFORE the
    project's files last changed (it runs old code). The sentence that says so, or None (nothing stopped). Never raises.
    """
    try:
        if not port:
            return None
        root = Path(workspace).resolve()
        pid = port_owner_pid(port, root)
        if not pid or pid == os.getpid() or not started_by_framework(pid):
            return None
        started = process_start_time(pid)
        if started is None or newest_program_change(root) <= started + STALE_COPY_MARGIN_SECONDS:
            return None
        import signal
        import time as _time
        try:
            group = os.getpgid(pid)
        except OSError:
            return None
        if group == os.getpgrp():
            return None  # never the framework's own process group
        when = _time.strftime("%H:%M:%S", _time.localtime(started))
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(group, sig)
            except (ProcessLookupError, PermissionError):
                pass
            waited = 0.0
            while waited < STOP_WAIT_SECONDS and port_open(port):
                await asyncio.sleep(0.2)
                waited += 0.2
            if not port_open(port):
                break
        logger.info(f"program_run_check: stopped the stale copy (pid {pid}, started {when}) that held port {port}.")
        return (f"a copy of the program started at {when} - before the project's files last changed - still held port "
                f"{port} and ran the OLD code; the framework stopped it")
    except Exception as err:
        logger.debug(f"stop_stale_copy({port}) failed: {err}")
        return None


def self_bind_problem(command: str, port: int, output: str, root: Any) -> str:
    """The program reported its port in use although the port was free when it started: it binds the port twice."""
    return (f"the program does not start: `{command}` stopped with \"Address already in use\" although port {port} was FREE "
            f"when it started - the program itself opens port {port} TWICE (e.g. an HTTP server for the page AND a "
            f"second socket server on the same port, or two listen() calls):\n{error_excerpt(output, root)}\n"
            f"ONE server must listen on port {port} and do everything: send the page and its .js / .css files for HTTP "
            "GET requests and answer the game's requests (or accept its WebSocket) on that same server. Remove the second "
            "server, then run the program with command_executor until it keeps running.")


_LIB_IMPORT_NAME_RE = re.compile(r"cannot import name '(\w+)' from '([\w.]+)'")
_LIB_MODULE_ATTR_RE = re.compile(r"module '([\w.]+)' has no attribute '(\w+)'")
_LIB_OBJECT_ATTR_RE = re.compile(r"'(\w+)' object has no attribute '(\w+)'")
_LIB_MISSING_RE = re.compile(r"No module named '([\w.]+)'")
_LIB_PROBE = (
    "import importlib,inspect,json,sys\n"
    "mod,cls=sys.argv[1],sys.argv[2]\n"
    "m=importlib.import_module(mod)\n"
    "o=getattr(m,cls) if cls else m\n"
    "names=[n for n in dir(o) if not n.startswith('_') and (cls or not inspect.ismodule(getattr(o,n,None)))]\n"
    "print('TE_NAMES '+json.dumps(names[:400]))\n")


async def library_names_hint(output: str, workspace: Any) -> str:
    """
    Round 5e: an error about a name an INSTALLED library does not have, with the names it really has. A 4B model wrote
    `from flask import Flask, request, jsonify, websocket`, then `from flask import SocketIO`, then `from flask_socketio
    import SocketIO, WebSocket` (2026-11-11 16:26-17:35): it guesses the names of a library; the framework can read them.
    '' when the error is another one, the module is a file of the project, or the library cannot be loaded.
    """
    try:
        root = Path(workspace).resolve()
        text = output or ""
        missing = _LIB_MISSING_RE.search(text)
        match = _LIB_IMPORT_NAME_RE.search(text)
        attr = _LIB_MODULE_ATTR_RE.search(text)
        obj = _LIB_OBJECT_ATTR_RE.search(text)
        module, cls, wrong = None, "", None
        if match:
            wrong, module = match.group(1), match.group(2)
        elif attr:
            module, wrong = attr.group(1), attr.group(2)
        elif obj:
            cls, wrong = obj.group(1), obj.group(2)
            for rel in _project_files(root, (".py",)):
                found = re.search(r"^from\s+([\w.]+)\s+import\s+[^\n]*\b" + re.escape(cls) + r"\b", _read(root / rel), re.MULTILINE)
                if found:
                    module = found.group(1)
                    break
        elif missing:
            name = missing.group(1)
            top = name.split(".")[0]
            if (root / top).exists() or (root / f"{top}.py").exists():
                return ""
            return (f"\n[Framework]: the library '{top}' is NOT installed here. Use a library that is installed, or the "
                    f"standard library, or install it: `pip install {top.replace('_', '-')}` (command_executor) and name "
                    "it in requirements.txt.")
        if not module or not wrong:
            return ""
        top = module.split(".")[0]
        if (root / top).is_dir() or (root / f"{top}.py").is_file():
            return ""  # a module of the project: the test diagnosis and the CODE MAP name its definitions
        from src.tools.sandbox_runner import run_sandboxed
        probe = root / ".te_background" / "te_library_probe.py"
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_text(_LIB_PROBE, encoding="utf-8")
        try:
            result = await run_sandboxed(f"python {shlex.quote(str(probe))} {shlex.quote(module)} {shlex.quote(cls or '')}",
                                         root, 20, tool_name="program_run_check", agent_id="framework")
        finally:
            try:
                probe.unlink()
            except OSError:
                pass
        line = next((l for l in (result.stdout or "").splitlines() if l.startswith("TE_NAMES ")), None)
        if not line:
            return ""
        names = json.loads(line[len("TE_NAMES "):])
        if not names or wrong in names:
            return ""
        import difflib
        close = difflib.get_close_matches(wrong, names, n=5, cutoff=0.5)
        lowered = [n for n in names if wrong.lower().replace("_", "") in n.lower().replace("_", "") and n not in close]
        rest = [n for n in names if n not in close and n not in lowered]
        shown = (close + lowered + rest)[:40]
        owner = f"{module}.{cls}" if cls else module
        return (f"\n[Framework]: '{wrong}' does not exist in the installed '{owner}'. Do not guess another name - the names it "
                f"really has: {', '.join(shown)}{', ...' if len(names) > len(shown) else ''}."
                + (f" Closest: {', '.join(close)}." if close else ""))
    except Exception as err:
        logger.debug(f"program_run_check: library names hint failed: {err}")
        return ""


# Round 5m: 2026-11-19 17:29 W1's src/server/server.js made `http.createServer(...)` and a WebSocket server on it, and no
# `.listen(...)` anywhere; its game timers kept Node running, so the run check took it for a server that had started.
_JS_MAKES_SERVER_RE = re.compile(r"\b(?:https?\.)?createServer\s*\(|\bexpress\s*\(\s*\)")
_JS_LISTEN_RE = re.compile(r"\.listen\s*\(")
_JS_WS_OWN_PORT_RE = re.compile(r"\bnew\s+(?:WebSocket\.Server|WebSocketServer|\w+\.WebSocketServer)\s*\(\s*\{[^}]*\bport\s*:")


def never_listens_problem(workspace: Any, entry: str, command: str) -> Optional[str]:
    """
    Round 5m: a JavaScript start file (with the local files it requires) that makes an HTTP server but never calls
    `.listen(...)` - it may keep running (its timers do), yet no port is open. None when it listens (or is no such file).
    """
    try:
        root = Path(workspace)
        if not str(entry).lower().endswith((".js", ".mjs", ".cjs")):
            return None
        source = _read(root / entry)
        sources = [source]
        for spec in _RELATIVE_REQUIRE_RE.findall(source):
            target = (root / entry).parent / spec
            for candidate in (target, target.with_name(target.name + ".js"), target / "index.js"):
                if candidate.is_file():
                    sources.append(_read(candidate))
                    break
        combined = "\n".join(sources)
        made = _JS_MAKES_SERVER_RE.search(source)
        if not made or _JS_LISTEN_RE.search(combined) or _JS_WS_OWN_PORT_RE.search(combined):
            return None
        line = source.count("\n", 0, made.start()) + 1
        return (f"the program does not listen: `{command}` keeps running, but {entry} creates its server "
                f"(`{made.group(0).rstrip('( ')}(...)`, line {line}) and nothing calls `.listen(...)` - no port is open, so "
                "nobody can open the game (what keeps it running is a timer, not the server). Start the server at the end "
                f"of {entry}: `if (require.main === module) {{ server.listen(PORT, '0.0.0.0', () => console.log(`Server on "
                "port ${PORT}`)); }` with `const PORT = process.env.PORT || 3000;` (the tests that load the module do not "
                "start it then), and start the game timers there too.")
    except Exception as err:
        logger.debug(f"never_listens_problem failed: {err}")
        return None


async def program_run_problem(workspace: Any, agent_id: str = "framework") -> Optional[str]:
    """
    Why the project's server does not start (or does not send a page), or None (it runs, there is no server code, or the
    check cannot run). Runs its start command for RUN_CHECK_SECONDS. Never raises.
    """
    try:
        root = Path(workspace).resolve()
        found = server_entry(root)
        if not found:
            return None
        command, entry = found
        from src.tools.sandbox_runner import run_sandboxed
        port = server_port(root, entry)
        pages = html_pages(root)
        probe_task = None
        # Round 5i: the port before the start - a copy that runs old code is stopped, a free port shows a self-inflicted
        # "Address already in use"
        free_before: Optional[bool] = None
        if port:
            free_before = not port_open(port)
            if not free_before and await stop_stale_copy(port, root):
                free_before = not port_open(port)
            if not free_before:  # Round 5s: a program an agent left running in an EARLIER framework run
                from src.utils.orphans import free_port_from_orphan
                if await free_port_from_orphan(port):
                    free_before = not port_open(port)

        missing_assets: List[Tuple[str, str, Optional[int]]] = []
        asset_page: List[str] = []
        first_answer: List[Any] = []

        async def probe_later():
            await asyncio.sleep(HTTP_PROBE_DELAY_SECONDS)
            answer = await _http_probe(port)
            first_answer.append(answer)
            if answer and answer[0] == 200 and "html" in answer[1].lower() and answer[2]:
                # Round 5w: the page's script / style files, asked for the way a browser asks - while it still runs
                page = served_page(root, pages, answer[2])
                if page:
                    asset_page.append(page)
                    missing_assets.extend(await missing_page_assets(port, root, page))
            return answer
        if port and pages:
            probe_task = asyncio.ensure_future(probe_later())
        result = await run_sandboxed(command, root, RUN_CHECK_SECONDS, tool_name="program_run_check", agent_id=agent_id)
        probe = None
        if probe_task is not None:
            try:
                probe = await asyncio.wait_for(probe_task, HTTP_PROBE_TIMEOUT_SECONDS * 3)
            except Exception:
                probe = first_answer[0] if first_answer else None  # Round 5w: GET / was answered; the page's files took long
        output = f"{result.stdout or ''}\n{result.stderr or ''}"
        if result.status in ("blocked", "error"):
            return None
        if _ADDRESS_IN_USE_RE.search(output) and port and free_before and _port_from_output(output) in (None, port) \
                and not port_open(port):
            # Round 5i: the port was free before the start and is free again after the crash: the program took it twice
            logger.info(f"program_run_check: `{command}` reported port {port} in use although it was free: it binds it twice.")
            return self_bind_problem(command, port, output, root)
        if _ADDRESS_IN_USE_RE.search(output):
            # Round 4f: a copy the project's workers started still runs (2026-10-29 23:47 and 00:10: `npm start &` of W5):
            # its page is checked instead; a port of another program is not judged
            busy_port = _port_from_output(output) or port
            if pages and busy_port and port_owner_in_workspace(busy_port, root):
                logger.info(f"program_run_check: the project's own server runs on port {busy_port}; checking its page.")
                answer = await _http_probe(busy_port)
                problem = _page_problem(answer, busy_port, pages, root=root, entry=entry)
                if problem is None and answer and answer[0] == 200 and "html" in answer[1].lower() and answer[2]:
                    # Round 6e: the page's files too, as on a fresh start (Round 5w). 2026-12-02 14:59-15:18 every check of
                    # the game found the server already running and passed: its client.js imported /src/snake.js (404).
                    page = served_page(root, pages, answer[2])
                    if page:
                        problem = page_assets_problem(busy_port, page, await missing_page_assets(busy_port, root, page),
                                                      root, entry)
                return problem
            logger.info(f"program_run_check: `{command}` found its port in use (another copy runs?); not judged.")
            return None
        if result.status == "completed" and (result.returncode == 127 or _MISSING_TOOL_RE.search(output)):
            logger.info(f"program_run_check: `{command}` could not start its interpreter (not installed?); not judged.")
            return None
        if result.status == "completed":
            if result.returncode not in (0, None):
                return (f"the program does not start: `{command}` stopped with an error (exit code {result.returncode}):\n"
                        f"{error_excerpt(output, root)}" + known_cause_hint(output)  # Round 5j
                        + "\nRun it with command_executor, fix the error, and run it again until it keeps "
                        "running." + await library_names_hint(output, root))
            hint = ""
            if entry.lower().endswith((".js", ".mjs", ".cjs")):
                uncalled = uncalled_start_functions(_read(root / entry))
                if uncalled:
                    name, line = uncalled[0]
                    hint = (f" {entry} defines `{name}()` (line {line}), which starts the server, but nothing calls it. "
                            f"Call it at the end of the file: `if (require.main === module) {{ {name}(); }}` (the tests "
                            "that load the module do not start it then).")
            shown = _tail(output, 3)
            if not hint and entry.lower().endswith(".py") and _PY_APP_RE.search(_read(root / entry)):
                source = _read(root / entry)
                run = "socketio.run(app, host='0.0.0.0', port=5000)" if re.search(r"^\w+\s*=\s*SocketIO\s*\(", source, re.MULTILINE) \
                    else "app.run(host='0.0.0.0', port=5000)"
                hint = (f" {entry} creates the Flask app, but nothing STARTS it. Add at the end of the file:\n"
                        f"if __name__ == '__main__':\n    {run}\n(code_editor 'replace_function' adds this block: send it as "
                        "'code'.)")
            if not hint and entry.lower().endswith((".js", ".mjs", ".cjs")):
                # Round 5d: a file that only defines and exports (a class with the server in a method nobody calls)
                source = _read(root / entry)
                if re.search(r"^\s*(?:module\.exports|export\s)", source, re.MULTILINE):
                    hint = (f" {entry} only DEFINES and exports its code - nothing in it runs when it is started. Add the "
                            "lines that create and start the server at the end of the file, e.g. `if (require.main === "
                            "module) { /* create the server object and call the method that makes it listen */ }` - or "
                            "make the start script run the file that does.")
            return (f"the program does not keep running: `{command}` ended at once (exit code 0"
                    + (f", output: {shown}" if shown else ", no output") + "), so the server never listens and nobody can "
                    f"open it.{hint}")
        # still running when the time was up: it started
        if not port:
            silent = never_listens_problem(root, entry, command)  # Round 5m
            if silent:
                return silent
        if pages:
            problem = _page_problem(probe, port, pages, output, root, entry)
            if problem is None and asset_page and missing_assets:
                problem = page_assets_problem(port, asset_page[0], missing_assets, root, entry)
            return problem
        return None
    except Exception as err:
        logger.warning(f"program_run_check: the check failed ({err}); not blocking.")
        return None


def planned_files(workspace: Any) -> List[str]:
    """The files PROJECT_STRUCTURE.md lists under 'Files To Create' (planned at the kick-off)."""
    text = _read(Path(workspace) / "PROJECT_STRUCTURE.md")
    section = text.split("## Files To Create", 1)
    if len(section) < 2:
        return []
    files = []
    for line in section[1].splitlines():
        if line.startswith("## "):
            break
        match = re.match(r"^\s*-\s+`?([^`\s]+)`?\s*$", line)
        if match:
            files.append(match.group(1))
    return files


def _tests_command(root: Path) -> str:
    """Round 4f: the command that runs this project's tests (pytest for Python tests, else `node --test` with the files)."""
    from src.utils.test_runs import project_test_files
    if any(f.endswith(".py") for f in project_test_files(root)):
        return "python -m pytest -q"
    from src.utils.js_test_checks import node_test_command
    return node_test_command(root)


def readme_command_problems(workspace: Any, readme: Optional[str] = None) -> List[str]:
    """The commands a README tells the user to run that cannot work in this project (see the module docstring)."""
    problems: List[str] = []
    try:
        root = Path(workspace).resolve()
        commands = [(name, command) for name, command in _readme_commands(root) if readme is None or name == readme]
        if not commands:
            return problems
        package = _package(root)
        has_package = (root / "package.json").is_file()
        scripts = (package or {}).get("scripts") or {}
        entry = server_entry(root)
        planned = set(planned_files(root))
        npm = [(name, command) for name, command in commands if command.startswith("npm ")]
        if npm and not has_package:
            names = sorted({name for name, _ in npm})
            shown = ", ".join(f"`{command}`" for _, command in npm[:4])
            alternative = f" (`{entry[0]}`)" if entry else ""
            problems.append(
                f"{', '.join(names)} tells the user to run {shown}, but the project has NO package.json, so npm fails "
                "(\"ENOENT: no such file or directory, open 'package.json'\"). Write the commands that work in this project"
                f"{alternative} - e.g. `{_tests_command(root)}` for the tests - or add a package.json with those scripts.")
        elif npm and isinstance(scripts, dict):
            for name, command in npm:
                wanted = command.split(None, 2)[1:]
                script = wanted[1] if wanted and wanted[0] == "run" and len(wanted) > 1 else (
                    wanted[0] if wanted and wanted[0] in ("start", "test") else None)
                if script and script not in scripts and not (script == "start" and (root / "server.js").is_file()):
                    problems.append(f"{name} tells the user to run `{command}`, but package.json has no \"{script}\" "
                                    "script: add it, or write the command that works.")
        for name, command in commands:
            parts = command.split()
            if parts[0] == "npm":
                continue
            if parts[1] == "-m":  # Round 5o
                if not module_file(root, parts[2]) and f"{parts[2].replace('.', '/')}.py" not in planned:
                    problems.append(f"{name} tells the user to run `{command}`, but there is no "
                                    f"{parts[2].replace('.', '/')}.py.")
                continue
            target = parts[1].lstrip("./")
            if target.endswith(".py") and (root / target).is_file() and python_command(root, target).startswith("python -m"):
                works = python_command(root, target)
                top = PurePosixPath(target).parts[0]
                problems.append(f"{name} tells the user to run `{command}`, but {target} imports its own package "
                                f"(`from {top}. ...`): started that way, Python puts {top}/ itself on the import path and "
                                f"it stops with \"ModuleNotFoundError: No module named '{top}'\". Write `{works}` (run from "
                                "the project folder) - do not change the imports.")
                continue
            if (root / target).exists() or target in planned:
                continue
            same = [rel for rel in _project_files(root, (PurePosixPath(target).suffix,))
                    if PurePosixPath(rel).name == PurePosixPath(target).name]
            problems.append(f"{name} tells the user to run `{command}`, but there is no {target}"
                            + (f" (the project has {same[0]}: `{parts[0]} {same[0]}`)." if same else "."))
    except Exception as err:
        logger.debug(f"readme_command_problems failed: {err}")
    return problems

RUN_CHECK_TAG = "[Framework Run Check]"


async def audit_run_note(manager: Any) -> Optional[str]:
    """
    Round 4d: the note a PM gets when it enters pm_audit - what the framework found when it started the project's program
    the way a user would (server start, the page for GET /, the pages' script / style files, the README's commands), or
    None when the project has nothing of that to check. Never raises.
    """
    try:
        project = getattr(manager, "current_project", None)
        session = getattr(manager, "current_session", None)
        if not project or not session:
            return None
        from src.config.settings import settings
        from src.tools.sandbox_runner import resolve_shared_workspace
        workspace = resolve_shared_workspace(settings.PROJECTS_BASE_DIR, str(project), str(session))
        root = Path(workspace).resolve()
        if not root.is_dir():
            return None
        entry = server_entry(root)
        problems: List[str] = []
        if entry:
            problem = await program_run_problem(root)
            if problem:
                problems.append(problem)
        from src.tools.project_links_check import html_reference_problems
        for page in html_pages(root)[:10]:
            problems.extend(html_reference_problems(root, page))
        problems.extend(readme_command_problems(root))
        # Round 5b: code that nothing of the program uses, tests that test nothing, and the objective itself
        from src.utils.product_check import product_note, product_problems
        problems.extend(product_problems(root))
        product = product_note(root)
        tail = f"\n\n{product}" if product else ""
        if problems:
            return (f"{RUN_CHECK_TAG}: before this audit the framework started the project the way a user would. It does "
                    "NOT work yet:\n- " + "\n- ".join(problems[:6]) + "\nThe project is NOT finished, even if every task is "
                    "and the tests pass: create ONE task that names these problems and their files (project_management "
                    "add_task), assign it in pm_manage, and do not report the project as complete." + tail)
        if entry:
            return (f"{RUN_CHECK_TAG}: before this audit the framework started the project: `{entry[0]}` keeps running"
                    + (" and sends the page for GET /" if html_pages(root) and server_port(root, entry[1]) else "")
                    + ". Go on with the audit." + tail)
        return product
    except Exception as err:
        logger.warning(f"program_run_check: the audit check failed ({err}); no note.")
        return None

# END OF FILE src/utils/program_run_check.py
