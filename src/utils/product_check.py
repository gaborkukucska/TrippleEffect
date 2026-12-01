# START OF FILE src/utils/product_check.py
"""
Round 5b: is what was built the thing that was asked for? Facts the framework reads from the finished workspace.

2026-11-10 (Local_Snake_Multiplayer): all five kick-off tasks were finished, the tests "passed", the program started, the
PM's audit answered its three questions (no open task, tests exist, tests pass) and reported "Project Audit Complete" -
20 minutes after the start. What was built: a page with a name form and a leaderboard. There was NO game:

* `src/snake.js` (the snake logic of Task 1) was loaded by nothing but its test. The page the server sends never used it,
  and no file drew a snake or read a key. The plan had no task for the part of the program a player sees.
* `tests/snake.test.js` defined two exported functions full of checks and never called them, and registered no test.
  `node --test` reports such a file as "tests 1, pass 1" (the file itself), so every check of a test run was green.

Nothing looked at the result as a whole. This module gives the audit three facts no model has to guess:

* unused_modules(): code files of the project that no file of the program loads - only tests, or nothing. Reported only
  when the project HAS a program to start (a server, a page, a package.json "main"/"start", a Python __main__); in a
  library every module is used by tests only, and that is fine.
* tests_that_test_nothing(): test files in which nothing runs - no test()/it()/describe() and no statement that calls
  code (JavaScript), no test function or TestCase (Python).
* objective(): the objective of PROJECT_PLAN.md, which the audit prompt never showed (the PM's history is cleared when it
  enters the audit), so that the PM can answer whether a user can DO what it promises.

Reads files only. Nothing here raises.
"""
import json
import logging
import re
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

PRODUCT_CHECK_TAG = "[Framework Product Check]"
MAX_SOURCE_BYTES = 400_000
_SKIP_DIRS = frozenset({"node_modules", ".git", ".venv", "venv", "__pycache__", "dist", "build", "coverage",
                        ".te_background", ".pytest_cache", "research", "docs"})
_JS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")
_PY = (".py",)
_REFERRERS = _JS + _PY + (".html", ".htm", ".json")
_NOT_MODULES = frozenset({"conftest.py", "setup.py", "__init__.py", "__main__.py", "manage.py", "wsgi.py", "asgi.py"})
_CONFIG_NAME_RE = re.compile(r"(?:^|[./-])(?:config|rc)\.[cm]?[jt]s$|\.config\.[cm]?[jt]s$|\.d\.ts$", re.IGNORECASE)
_PY_MAIN_RE = re.compile(r"""^if\s+__name__\s*==\s*['"]__main__['"]\s*:""", re.MULTILINE)
_STATIC_SERVE_RE = re.compile(r"\breadFile(?:Sync)?\s*\(|\bcreateReadStream\s*\(|\bexpress\.static\s*\(|\bsendFile\s*\(|"
                              r"SimpleHTTPRequestHandler|StaticFiles\s*\(|send_from_directory\s*\(")


def _read(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_SOURCE_BYTES:
            return ""
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _files(root: Path, suffixes: Tuple[str, ...]) -> List[str]:
    found: List[str] = []
    try:
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root)
            if set(rel.parts[:-1]) & _SKIP_DIRS or any(part.startswith(".") for part in rel.parts[:-1]):
                continue
            if path.suffix.lower() in suffixes and path.is_file():
                found.append(rel.as_posix())
            if len(found) >= 400:
                break
    except (OSError, ValueError):
        pass
    return found


def _is_test(rel: str) -> bool:
    try:
        from src.tools.project_links_check import is_test_file
        return bool(is_test_file(rel))
    except Exception:
        name = PurePosixPath(rel).name
        return name.startswith("test_") or ".test." in name or ".spec." in name or "tests" in PurePosixPath(rel).parts


def objective(workspace: Any, limit: int = 600) -> Optional[str]:
    """The objective of the project's PROJECT_PLAN.md ('**Objective:** ...'), or None."""
    try:
        text = _read(Path(workspace) / "PROJECT_PLAN.md")
        match = re.search(r"^\W*objective\W*[:\-]\s*(.+?)(?=\n\s*\n|\n\W*(?:tech stack|tasks?|plan)\b|\Z)", text,
                          re.IGNORECASE | re.MULTILINE | re.DOTALL)
        if not match:
            return None
        found = " ".join(match.group(1).replace("*", "").split())
        return found[:limit] + ("..." if len(found) > limit else "") if found else None
    except Exception:
        return None


# --------------------------------------------------------------------------------------------------------------------------
# code that nothing of the program uses
# --------------------------------------------------------------------------------------------------------------------------
def program_entries(root: Path) -> List[str]:
    """What a user starts or opens: the server file, HTML pages, package.json main / start script, Python __main__ files."""
    entries: List[str] = []
    try:
        from src.utils.program_run_check import html_pages, server_entry
        entry = server_entry(root)
        if entry:
            entries.append(entry[1])
        entries.extend(html_pages(root)[:20])
    except Exception:
        pass
    try:
        package = json.loads(_read(root / "package.json") or "{}")
        if isinstance(package, dict):
            main = package.get("main")
            if isinstance(main, str) and (root / main).is_file():
                entries.append(PurePosixPath(main).as_posix().lstrip("./"))
            for name in ("start", "dev", "serve"):
                script = (package.get("scripts") or {}).get(name) if isinstance(package.get("scripts"), dict) else None
                for found in re.findall(r"[\w./-]+\.(?:m?js|cjs|ts|py)\b", str(script or "")):
                    if (root / found).is_file():
                        entries.append(found.lstrip("./"))
    except (ValueError, TypeError):
        pass
    for rel in _files(root, _PY):
        if not _is_test(rel) and (PurePosixPath(rel).name in ("main.py", "app.py", "__main__.py", "manage.py")
                                  or _PY_MAIN_RE.search(_read(root / rel))):
            entries.append(rel)
    return list(dict.fromkeys(entries))


def _mentions(source: str, rel: str) -> bool:
    """True when a file's text names the module: its file name in a string, or an import of its module name."""
    path = PurePosixPath(rel)
    stem = path.stem
    if re.search(r"""['"`/]""" + re.escape(stem) + r"""(?:\.[cm]?[jt]sx?|\.py)?['"`?#]""", source):
        return True
    if path.suffix == ".py":
        return bool(re.search(rf"^\s*(?:from\s+[\w.]*\b{re.escape(stem)}\b[\w.]*\s+import|import\s+[\w., ]*\b{re.escape(stem)}\b|"
                              rf"from\s+[\w.]+\s+import\s+[\w, ()]*\b{re.escape(stem)}\b)", source, re.MULTILINE))
    return False


def unused_modules(workspace: Any, limit: int = 4) -> List[Tuple[str, List[str], str]]:
    """
    (file, the names it defines, who uses it) for every code file of a project WITH a program that no file of the
    program loads: 'only its tests' or 'no file at all'. Empty for a project without anything to start.
    """
    try:
        root = Path(workspace).resolve()
        entries = program_entries(root)
        if not entries:
            return []
        code = [rel for rel in _files(root, _JS + _PY)
                if not _is_test(rel) and PurePosixPath(rel).name not in _NOT_MODULES and not _CONFIG_NAME_RE.search(rel)]
        referrers = {rel: _read(root / rel) for rel in _files(root, _REFERRERS) if PurePosixPath(rel).name != "package-lock.json"}
        program = {rel: text for rel, text in referrers.items() if not _is_test(rel)}
        tests = {rel: text for rel, text in referrers.items() if _is_test(rel)}
        found: List[Tuple[str, List[str], str]] = []
        for rel in code:
            if rel in entries:
                continue
            if any(other != rel and _mentions(text, rel) for other, text in program.items()):
                continue
            # a server that sends the files of a folder uses every file in it (Round 5w: also a folder named by its own
            # name or path - src/ui/ served as path.join(__dirname, '..', 'ui') - see page_folder_names)
            if any(_STATIC_SERVE_RE.search(text) and _names_page_folder(text, rel)
                   for other, text in program.items() if other != rel and other.endswith(_JS + _PY)):
                continue
            names: List[str] = []
            try:
                from src.utils.symbols import find_symbols
                names = [s.name for s in find_symbols(_read(root / rel), rel) or [] if s.parent is None][:6]
            except Exception:
                names = []
            users = [other for other, text in tests.items() if _mentions(text, rel)]
            found.append((rel, names, f"only by its tests ({', '.join(users[:2])})" if users else "by no file at all"))
            if len(found) >= limit:
                break
        return found
    except Exception as err:
        logger.debug(f"product_check: unused_modules failed: {err}")
        return []


# --------------------------------------------------------------------------------------------------------------------------
# Round 5d: a page and the server it needs
# --------------------------------------------------------------------------------------------------------------------------
# 2026-11-11 (WiFi_Multiplayer_Snake, qwen3.5 4B): all nine tasks finished, the tests passed, the audit reported the project
# complete. The user ran `npm start` - "nothing happened" - and got 404 for /api/leaderboard/top:
#   * `npm start` ran src/network_server.js, which only DEFINES a class and exports it: the process ended at once;
#   * no file of the project sent public/index.html, and nothing answered the page's fetch('/api/leaderboard/...');
#   * public/client.js, loaded by the page with <script src>, began with `require('./game_logic')` - a browser has no
#     require(), so the script stopped at its first line.
# Every module looked right alone; nothing joined them. These are facts a program can read from the files.
_SCRIPT_TAG_RE = re.compile(r"<script\b([^>]*)\bsrc\s*=\s*([\"'])(.*?)\2([^>]*)>", re.IGNORECASE)
_MODULE_TYPE_RE = re.compile(r"""type\s*=\s*["']module["']""", re.IGNORECASE)
_REQUIRE_CALL_RE = re.compile(r"(?<![\w.$])require\s*\(")
_ESM_LINE_RE = re.compile(r"^\s*(?:import\s+[\w{*'\"]|export\s+(?:default|const|let|var|function|class|async|\{))", re.MULTILINE)
# Round 5g: 2026-11-16 public/client.js (loaded by public/index.html) ended with `module.exports = { ... };` for its Node tests:
# in the browser that line stops with "ReferenceError: module is not defined".
_EXPORTS_USE_RE = re.compile(r"(?<![\w$.])(?:module\.exports|exports\.[A-Za-z_$][\w$]*)\s*=(?!=)")
_FETCH_PATH_RE = re.compile(r"""\bfetch\s*\(\s*[`'"](/[\w./-]*)""")
_WEBSOCKET_NEW_RE = re.compile(r"\bnew\s+WebSocket\s*\(")
_SERVER_CODE_RE = re.compile(r"\.listen\s*\(|\bcreateServer\s*\(|WebSocket(?:\.Server|Server)\s*\(|\bserve_forever\s*\(|"
                             r"\bapp\.run\s*\(|\buvicorn\.run\s*\(|\bHTTPServer\s*\(|\bsocketio\.run\s*\(")
# Round 5i: code that ACCEPTS WebSocket connections (a library's server, or the handshake written by hand). 2026-11-17
# (WiFi_Snake_Multiplayer) public/client.js opened `new WebSocket(...)`; server/server.py was a "WebSocket-compatible TCP
# server" - raw sockets exchanging JSON, no handshake - so no browser could ever connect, and nothing said so.
_WS_SERVER_RE = re.compile(
    r"\bwebsockets\.(?:asyncio\.)?(?:server\.)?serve\s*\(|\bflask_sock\b|"
    r"\bflask_socketio\b|\bSocketIO\s*\(|\bWebSocketResponse\s*\(|\.websocket\s*\(|\btornado\.websocket\b|"
    r"\bWebSocketRoute\b|\bWebsocketConsumer\b|"
    r"Sec-WebSocket-Accept|258EAFA5-E914-47DA-95CA-C5AB0DC85B11|"
    r"require\(\s*['\"](?:ws|socket\.io|express-ws)['\"]\s*\)|\bfrom\s+['\"](?:ws|socket\.io)['\"]|"
    r"\bWebSocket\.Server\s*\(|\bWebSocketServer\s*\(|\.on\(\s*['\"]upgrade['\"]", re.MULTILINE)
# Round 5n: 2026-11-19 server.py had `from websockets.server import serve` and an `async def _handle_websocket(...)`, and
# nothing called serve(): no WebSocket server ever ran, and the import alone counted as one. A websockets import counts
# when one of its names is CALLED (`serve(handler, ...)`); `import websockets` counts with `websockets.serve(` above.
_WS_FROM_IMPORT_RE = re.compile(r"^[ \t]*from[ \t]+websockets(?:\.[\w.]+)?[ \t]+import[ \t]+(?:\(([^)]*)\)|([\w \t,]+))",
                                re.MULTILINE)


def accepts_websocket(source: Optional[str]) -> bool:
    """Round 5n: True when this server code accepts WebSocket connections (see _WS_SERVER_RE and _WS_FROM_IMPORT_RE)."""
    text = str(source or "")
    if _WS_SERVER_RE.search(text):
        return True
    for match in _WS_FROM_IMPORT_RE.finditer(text):
        for name in re.split(r"[\s,]+", match.group(1) or match.group(2) or ""):
            name = name.strip()
            if name and name not in ("as",) and re.search(r"(?<![\w.])" + re.escape(name) + r"\s*\(", text):
                return True
    return False


# Round 5i: `ws://${window.location.host}:8080` - location.host already holds the port ('localhost:8080')
_HOST_PLUS_PORT_RE = re.compile(r"\blocation\.host\b(?:\s*\}\s*:\s*\d|\s*\+\s*['\"`]:)")



def _server_code(rel: str, source: Optional[str]) -> bool:
    """Round 5i: the run check's rule for server code (Python's socket / socketserver servers included; a turtle game's
    `screen.listen()` is none), with this module's own pattern as the fallback."""
    try:
        from src.utils.program_run_check import is_server_source
        return is_server_source(rel, source or "")
    except Exception:
        return bool(_SERVER_CODE_RE.search(source or ""))


def _start_command(root: Path) -> str:
    """Round 5e: the project's own start command (a Python project was told to use `npm start`, 2026-11-11 16:26)."""
    try:
        from src.utils.program_run_check import server_entry
        entry = server_entry(root)
        if entry:
            return entry[0]
    except Exception:
        pass
    return "npm start" if (root / "package.json").is_file() else "python <the server file>"


def _serve_example(servers: Dict[str, str], folder: str, name: str) -> str:
    """Round 5e: how a server file sends a page - one line a small model can copy."""
    python = [rel for rel in servers if rel.endswith(".py")]
    if python and any("flask" in servers[rel].lower() for rel in python):
        up = "../" if "/" in sorted(python)[0] else ""
        return (f" With Flask: `app = Flask(__name__, static_folder='{up}{folder or '.'}', static_url_path='')` and in the "
                f"route for '/': `return app.send_static_file('{name}')`.")
    if any(rel.endswith((".js", ".mjs", ".cjs", ".ts")) and "express" in servers[rel] for rel in servers):
        return f" With express: `app.use(express.static(path.join(__dirname, '..', '{folder or '.'}')))`."
    return ""

def _page_scripts(root: Path, page: str, source: str) -> List[Tuple[str, bool]]:
    """(workspace-relative script file, loaded as a module?) for the local <script src> files of a page that exist."""
    found: List[Tuple[str, bool]] = []
    page_dir = (root / page).parent
    for match in _SCRIPT_TAG_RE.finditer(source):
        spec = match.group(3).split("?")[0].split("#")[0].strip()
        if not spec or re.match(r"^(?:[a-z]+:)?//", spec, re.IGNORECASE):
            continue
        is_module = bool(_MODULE_TYPE_RE.search(match.group(1) + " " + match.group(4)))
        candidates = ([page_dir / spec.lstrip("/"), root / "public" / spec.lstrip("/"), root / spec.lstrip("/")]
                      if spec.startswith("/") else [page_dir / spec])
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
                if resolved.is_file():
                    rel = resolved.relative_to(root).as_posix()
                    if (rel, is_module) not in found:
                        found.append((rel, is_module))
                    break
            except (OSError, ValueError):
                continue
    return found


def _unguarded_exports_line(source: str) -> Optional[int]:
    """Round 5g: the line of a `module.exports = ...` / `exports.x = ...` that no `typeof module` check guards, else None."""
    from src.utils.code_map import _blank_strings_and_comments
    if not source or "typeof module" in source or "typeof exports" in source:
        return None
    clean = _blank_strings_and_comments(source)
    found = _EXPORTS_USE_RE.search(clean)
    return clean.count("\n", 0, found.start()) + 1 if found else None


def _exports_problem_text(rel: str, page: str, line: int) -> str:
    return (f"`{rel}` is loaded by `{page}` in the BROWSER, but it sets `module.exports` (line {line}) without "
            "`if (typeof module !== 'undefined')`: a browser has no `module`, so the script stops there with "
            "\"ReferenceError: module is not defined\" (everything after that line never runs). Put the exports inside "
            "`if (typeof module !== 'undefined') { module.exports = { ... }; }` - code_editor replace_function with "
            "function='module.exports' does that for a page's script.")


def page_script_exports_note(workspace: Any, rel: Any, source: Optional[str]) -> Optional[str]:
    """Round 5g: the note for a page's browser script that sets unguarded exports (for the write-time checks), else None."""
    try:
        line = _unguarded_exports_line(source or "")
        if line is None:
            return None
        from src.utils.program_run_check import html_pages
        root = Path(workspace).resolve()
        target = str(rel or "").replace("\\", "/").lstrip("/")
        for page in html_pages(root)[:10]:
            if any(script == target for script, _m in _page_scripts(root, page, _read(root / page))):
                return _exports_problem_text(target, page, line)
    except Exception as err:
        logger.debug(f"product_check: page_script_exports_note failed: {err}")
    return None


def is_page_script(workspace: Any, rel: Any) -> bool:
    """Round 5g: True when a page of the workspace loads `rel` in the browser with a plain `<script src>` (no type="module").
    Never raises."""
    try:
        from src.utils.program_run_check import html_pages
        root = Path(workspace).resolve()
        target = str(rel or "").replace("\\", "/")
        while target.startswith("./"):
            target = target[2:]
        target = target.lstrip("/")
        for page in html_pages(root)[:10]:
            for script, is_module in _page_scripts(root, page, _read(root / page)):
                if script == target and not is_module:
                    return True
    except Exception as err:
        logger.debug(f"product_check: is_page_script failed: {err}")
    return False


def browser_script_problems(workspace: Any, limit: int = 3) -> List[str]:
    """Scripts a page loads that cannot run in a browser: Node's require(), or import/export without type="module"."""
    problems: List[str] = []
    try:
        from src.utils.code_map import _blank_strings_and_comments
        from src.utils.program_run_check import html_pages
        root = Path(workspace).resolve()
        seen = set()
        for page in html_pages(root)[:10]:
            for rel, is_module in _page_scripts(root, page, _read(root / page)):
                if rel in seen:
                    continue
                seen.add(rel)
                source = _read(root / rel)
                clean = _blank_strings_and_comments(source)
                call = _REQUIRE_CALL_RE.search(clean)
                if call and "typeof require" not in source and "typeof module" not in source:
                    line = clean.count("\n", 0, call.start()) + 1
                    shown = source.split("\n")[line - 1].strip()[:90]
                    problems.append(
                        f"`{rel}` is loaded by `{page}` in the BROWSER, but it calls `require(...)` (line {line}: `{shown}`). "
                        "A browser has no require(): the script stops there with \"ReferenceError: require is not "
                        "defined\" and nothing of it runs. Load every file the page needs with its own "
                        "`<script src=...>` tag in the page (a file that is shared with the server must not use "
                        "require/module.exports without `if (typeof module !== 'undefined')`), and put those files "
                        "where the server sends them.")
                elif _unguarded_exports_line(source):
                    problems.append(_exports_problem_text(rel, page, _unguarded_exports_line(source)))
                elif not is_module and _ESM_LINE_RE.search(clean):
                    problems.append(
                        f"`{rel}` uses `import` / `export`, but `{page}` loads it with a plain `<script src>`: a browser "
                        f"stops with a SyntaxError. Load it with `<script type=\"module\" src=...>`.")
                problems.extend(host_port_problems(rel, page, source))  # Round 5i
                if len(problems) >= limit:
                    return problems
    except Exception as err:
        logger.debug(f"product_check: browser_script_problems failed: {err}")
    return problems


def page_server_note(workspace: Any, rel: Any, source: Optional[str]) -> List[str]:
    """
    Round 5h: page_server_problems as a note when a page, a page's script or a server file is SAVED. 2026-11-16 src/server.js
    answered every request with "Server running" and never sent public/index.html; only the run task and the audit look
    for that, and the run never reached them. Never raises.
    """
    try:
        from src.tools.project_links_check import is_page_file
        root = Path(workspace).resolve()
        target = str(rel or "").replace("\\", "/").lstrip("/")
        is_server = bool(source) and target.endswith(_JS + _PY) and not _is_test(target) and _server_code(target, source)
        if not (is_page_file(target) or is_server or is_page_script(root, target)):
            return []
        return page_server_problems(root)
    except Exception as err:
        logger.debug(f"product_check: page_server_note failed: {err}")
        return []


def websocket_server_problem(page: str, servers: List[str]) -> str:
    """Round 5i: the page opens a WebSocket, and no server file of the project accepts one."""
    return (f"`{page}` opens a WebSocket (`new WebSocket(...)` in the page or its script), but NO server file of the project "
            f"ACCEPTS WebSocket connections (server code is in: {', '.join(servers[:4]) or 'no file'}). A TCP socket server "
            "that exchanges JSON lines is NOT a WebSocket server: a browser's WebSocket starts as an HTTP request "
            "(`Upgrade: websocket`) and needs the WebSocket handshake and frames, so the page can never connect. Either "
            "make the server that sends the page accept the WebSocket on the same port (Python: the `websockets` library or "
            "aiohttp's WebSocketResponse, if installed - with the standard library only, the handshake answer "
            "`Sec-WebSocket-Accept` and the frames are written by hand; Node: the `ws` package), or let the page talk to "
            "the server with fetch() requests to HTTP routes (e.g. POST /move, GET /state polled a few times a second) "
            "instead of a WebSocket.")


def host_port_problems(rel: str, page: str, source: str) -> List[str]:
    """Round 5i: a page script that adds a port to location.host (which already has one)."""
    problems: List[str] = []
    for index, line in enumerate(str(source or "").split("\n"), 1):
        stripped = line.strip()
        if stripped.startswith(("//", "*", "/*")) or not _HOST_PLUS_PORT_RE.search(line):
            continue
        problems.append(
            f"`{rel}` (loaded by `{page}`) adds a port to `location.host` (line {index}: `{stripped[:90]}`), but "
            "location.host already HAS the page's port ('localhost:8080'), so the address becomes "
            "'ws://localhost:8080:8080' and the connection fails (new WebSocket() throws a SyntaxError for it). Use "
            "`location.host` alone when the server is the one that sent the page, or `location.hostname` + ':' + the port.")
        break
    return problems


# Round 5r: the folders a project's pages and browser scripts live in. Their files are browser code - unless the project
# STARTS one of them, or one is server-side code that no page loads (see counts_as_server_file).
PAGE_FOLDERS = ("public", "static", "client")
_NODE_SERVER_MODULE_RE = re.compile(
    r"""\brequire\s*\(\s*['"](?:node:)?(?:http|https|http2|net|ws|express|socket\.io|fastify|koa)['"]\s*\)|"""
    r"""\bfrom\s+['"](?:node:)?(?:http|https|http2|net|ws|express|socket\.io|fastify|koa)['"]""")


def page_loaded_files(root: Path, pages: List[str]) -> set:
    """Round 5r: the local script files the pages load with <script src> (plain or module)."""
    loaded = set()
    for page in pages[:20]:
        for script, _module in _page_scripts(root, page, _read(root / page)):
            loaded.add(script)
    return loaded


def counts_as_server_file(rel: str, source: str, entry_file: Optional[str], browser_files: set) -> bool:
    """
    Round 5r: True when a non-test code file is to be read as SERVER code by page_server_problems. A file in a page
    folder (public/, static/, client/) counts when it is the file the project starts (server_entry), or when no page
    loads it and it is server-side code (Python, or JavaScript that loads http / net / ws / express / ...). Every other
    file counts as before (its server code decides).
    2026-11-28 16:29-20:15 (WiFi_Multiplayer_Snake_Game): the kick-off planned the server as public/server/server.js and
    `npm start` ran it, but every file under public/ was left out here, so Kick-off Task 5 was refused 70 times (and a PM
    task 9 times) with "NO server file of the project sends this page - the project has no file that starts a server": a
    finding no change could clear. PM1's answer, a second server public/main.js, was invisible for the same reason.
    """
    if _is_test(rel):
        return False
    parts = PurePosixPath(rel).parts
    if not parts or parts[0] not in PAGE_FOLDERS:
        return True
    if rel in browser_files:
        return False  # a script a page loads runs in the browser - also when the start-file guess picked it
    if entry_file and rel == entry_file:
        return True
    return rel.endswith(_PY) or bool(_NODE_SERVER_MODULE_RE.search(source or ""))


def page_folder_names(page: str) -> List[str]:
    """
    Round 5w: the names a server's static-file code may give the folder of `page`: its first folder (`public` of
    public/game/index.html), its own folder (`ui` of src/ui/index.html) and its whole folder path (`src/ui`). Only the
    first was looked for: 2026-12-01 15:00-15:21 W1's Kick-off Task 1 was refused 8 times with "`src/ui/index.html` ...
    NO server file of the project sends this page" while src/server/server.js served it with
    `express.static(path.join(__dirname, '..', 'ui'))`.
    """
    parent = PurePosixPath(page).parent
    if not parent.parts:
        return []
    return list(dict.fromkeys([parent.parts[0], parent.name, parent.as_posix()]))


def _names_page_folder(source: str, page: str) -> bool:
    return any(re.search(r"""['"`/]""" + re.escape(name) + r"""['"`/]""", source) for name in page_folder_names(page))


def page_server_problems(workspace: Any) -> List[str]:
    """A page that asks a server for something (fetch('/...'), a WebSocket) while no server of the project sends that
    page, and the request paths that no server file answers."""
    problems: List[str] = []
    try:
        from src.utils.program_run_check import html_pages, server_entry
        root = Path(workspace).resolve()
        pages = html_pages(root)
        if not pages:
            return problems
        entry = server_entry(root)  # Round 5r: the file the project starts is its server, wherever it lies
        entry_file = entry[1] if entry else None
        browser_files = page_loaded_files(root, pages)
        server_files = {}
        for rel in _files(root, _JS + _PY):
            source = _read(root / rel)
            if counts_as_server_file(rel, source, entry_file, browser_files):
                server_files[rel] = source
        servers = {rel: text for rel, text in server_files.items() if _server_code(rel, text)}
        for page in pages[:5]:
            text = _read(root / page) + "\n" + "\n".join(_read(root / rel) for rel, _m in _page_scripts(root, page, _read(root / page)))
            paths = list(dict.fromkeys(_FETCH_PATH_RE.findall(text)))
            wants_socket = bool(_WEBSOCKET_NEW_RE.search(text))
            if not paths and not wants_socket:
                continue
            folder = PurePosixPath(page).parts[0] if len(PurePosixPath(page).parts) > 1 else ""
            name = PurePosixPath(page).name
            served = any(name in source or (_STATIC_SERVE_RE.search(source) and _names_page_folder(source, page))
                         for source in servers.values())
            needs = ", ".join(([f"fetch('{paths[0]}')"] if paths else []) + (["a WebSocket"] if wants_socket else []))
            if not served:
                problems.append(
                    f"`{page}` needs a server (it uses {needs}), but NO server file of the project sends this page"
                    + (f" (server code is in: {', '.join(sorted(servers)[:4])})" if servers else " - the project has no "
                       "file that starts a server") + ". Opened as a file, or from a server on another port, those "
                    "requests fail (404). ONE server file must send the page for GET /, send its script and style "
                    "files, answer its requests" + (" and accept its WebSocket" if wants_socket else "")
                    + f" - all on ONE port - and the start command (`{_start_command(root)}`) must run that file."
                    + _serve_example(servers, folder, name))
            if served and wants_socket and not any(accepts_websocket(source) for source in servers.values()):
                problems.append(websocket_server_problem(page, sorted(servers)))
            unanswered = [path for path in paths
                          if len(path) > 1 and not any(path.rstrip("/") in source or "/".join(path.split("/")[:3]) in source
                                                       for source in servers.values())]
            if unanswered and served:
                problems.append(
                    f"`{page}` asks the server for {', '.join(f'`{p}`' for p in unanswered[:4])}, but no server file "
                    "of the project has a route for " + ("it" if len(unanswered) == 1 else "them")
                    + ": the page gets 404. Add the route(s) to the server that sends the page.")
            if problems:
                break
    except Exception as err:
        logger.debug(f"product_check: page_server_problems failed: {err}")
    return problems


# --------------------------------------------------------------------------------------------------------------------------
# test files in which nothing runs
# --------------------------------------------------------------------------------------------------------------------------
_JS_REGISTER_RE = re.compile(r"(?<![\w.$])(?:test|it|describe|suite)(?:\.\w+)?\s*\(")
_JS_DECLARATION_RE = re.compile(
    r"^(?:import\b|export\b|const\b|let\b|var\b|function\b|async\s+function\b|class\b|module\.exports\b|exports\.|"
    r"['\"]use strict['\"]|[})\];,]|$)")
_JS_VALUE_CALL_RE = re.compile(r"^(?:export\s+)?(?:const|let|var)\s+[\w${},\s:\[\]]+=\s*(?:await\s+)?(?!require\b|async\b|function\b)"
                               r"[\w$.]+\s*\((?![^)]*\)\s*=>)")
_PY_TEST_RE = re.compile(r"^\s*(?:async\s+)?def\s+test\w*\s*\(|^class\s+\w+\(.*TestCase.*\)\s*:", re.MULTILINE)


def js_test_runs_nothing(source: str) -> bool:
    """
    True for a JavaScript test file in which nothing runs when it is loaded: it registers no test (test / it / describe)
    and has no top-level statement that calls code - only imports, declarations and exports.
    """
    try:
        from src.utils.code_map import _blank_strings_and_comments
        clean = _blank_strings_and_comments(source)
    except Exception:
        return False
    if not clean.strip() or _JS_REGISTER_RE.search(clean):
        return False
    depth = 0
    for line in clean.split("\n"):
        text = line.strip()
        if depth == 0 and text:
            if _JS_VALUE_CALL_RE.match(text):
                return False  # `const result = run();`
            if not _JS_DECLARATION_RE.match(text):
                return False  # a statement: `movementTests();`, `assert.equal(...)`, `if (...)`
        depth = max(0, depth + text.count("{") + text.count("(") - text.count("}") - text.count(")"))
    return True


def tests_that_test_nothing(workspace: Any, files: Optional[List[str]] = None, limit: int = 4) -> List[Tuple[str, str]]:
    """(test file, why nothing in it is tested) for the workspace's test files - or the given ones."""
    found: List[Tuple[str, str]] = []
    try:
        root = Path(workspace).resolve()
        candidates = files if files is not None else [rel for rel in _files(root, _JS + _PY) if _is_test(rel)]
        for rel in candidates:
            name = PurePosixPath(rel).name
            source = _read(root / rel)
            if not source.strip() or name in _NOT_MODULES:
                continue
            if rel.endswith(_JS) and js_test_runs_nothing(source):
                defined: List[str] = []
                try:
                    from src.utils.symbols import find_symbols
                    defined = [s.name for s in find_symbols(source, rel) or [] if s.parent is None][:3]
                except Exception:
                    defined = []
                found.append((rel, (
                    "it registers NO test and calls nothing" + (f" (it only defines {', '.join(defined)})" if defined else "")
                    + ": a test runner reports such a file as passed without checking anything. Put every check inside "
                    "`test('what it checks', () => { ... });` with `const { test } = require('node:test');` (or `import "
                    "{ test } from 'node:test';`) and `assert` from 'node:assert'.")))
            elif rel.endswith(_PY) and (name.startswith("test_") or name.endswith("_test.py")) and not _PY_TEST_RE.search(source):
                found.append((rel, "it has no test function (`def test_...():`) and no TestCase class, so pytest collects "
                                   "nothing from it."))
            if len(found) >= limit:
                break
    except Exception as err:
        logger.debug(f"product_check: tests_that_test_nothing failed: {err}")
    return found


# --------------------------------------------------------------------------------------------------------------------------
# the note for the audit
# --------------------------------------------------------------------------------------------------------------------------
def product_problems(workspace: Any) -> List[str]:
    """The problems above as sentences for the PM (each one is work for a task)."""
    problems: List[str] = []
    try:
        root = Path(workspace).resolve()
        entries = program_entries(root)
        for rel, names, users in unused_modules(root):
            problems.append(
                f"`{rel}`" + (f" ({', '.join(names)})" if names else "") + f" is used {users}: nothing a user starts or opens"
                + (f" ({', '.join(f'`{e}`' for e in entries[:3])})" if entries else "") + " loads it, so its code does nothing "
                "for the user. Either the part of the program that must use it is MISSING (for a game or app: the page and "
                "the script that show it and take the input) or it is not connected - create a task that names the file to "
                "write or change and what it must do with this code.")
        problems.extend(page_server_problems(root))      # Round 5d
        problems.extend(browser_script_problems(root))   # Round 5d
        for rel, why in tests_that_test_nothing(root):
            problems.append(f"`{rel}` tests nothing: {why}")
    except Exception as err:
        logger.debug(f"product_check: product_problems failed: {err}")
    return problems


MAX_REPORT_REFUSALS = 2
_MESSAGE_KEYS = ("message_content", "content", "message", "text")


def audit_report_refusal(agent: Any, manager: Any, args: dict, project_name: Optional[str],
                         session_name: Optional[str]) -> Optional[str]:
    """
    Why a PM's completion report from the audit is NOT sent to the Admin AI yet (the product problems above), or None.
    After MAX_REPORT_REFUSALS refusals the report goes out - with the open findings added to it, so the Admin AI and the
    user are told the truth either way (a wrong finding must never lock a project in its audit). Mutates `args` then.
    """
    try:
        if getattr(agent, "agent_type", None) != "pm" or getattr(agent, "state", None) != "pm_audit":
            return None
        target = str(args.get("target_agent_id") or args.get("target") or args.get("to") or args.get("recipient") or "")
        if target != "admin_ai" or not project_name or not session_name:
            return None
        from src.config.settings import settings
        from src.tools.sandbox_runner import resolve_shared_workspace
        workspace = resolve_shared_workspace(settings.PROJECTS_BASE_DIR, str(project_name), str(session_name))
        problems = product_problems(workspace)
        if not problems:
            return None
        # counted per set of findings, for the PM's whole life: the same findings stop a report twice, not for ever
        counts = getattr(agent, "_product_report_refusals", None)
        counts = counts if isinstance(counts, dict) else {}
        signature = "|".join(sorted(problem[:60] for problem in problems))
        refused = int(counts.get(signature, 0))
        if refused >= MAX_REPORT_REFUSALS:
            key = next((k for k in _MESSAGE_KEYS if isinstance(args.get(k), str)), None)
            if key:
                args[key] = (args[key].rstrip() + "\n[Framework note for the Admin AI and the user: the framework's check of "
                             "the finished project found problems that are still OPEN:\n- " + "\n- ".join(problems) + "]")
            logger.warning(f"product_check: the audit report of '{getattr(agent, 'agent_id', '?')}' goes out with "
                           f"{len(problems)} open finding(s) after {refused} refusals.")
            return None
        counts[signature] = refused + 1
        agent._product_report_refusals = counts
        logger.warning(f"product_check: audit report of '{getattr(agent, 'agent_id', '?')}' NOT sent: {len(problems)} "
                       f"product problem(s): {problems[0][:160]}")
        return ("Your report was NOT sent: the project is not complete. The framework looked at the finished workspace and "
                "found:\n- " + "\n- ".join(problems) + "\nFor each finding create ONE task with project_management "
                "(action 'add_task': the file to write or change and what it must do), then request the state 'pm_manage' "
                "and assign the tasks. The audit runs again when they are finished.")
    except Exception as err:
        logger.debug(f"product_check: audit_report_refusal failed: {err}")
        return None


def product_note(workspace: Any) -> Optional[str]:
    """
    The note a PM gets when it enters the audit: the project's objective, the files of the program, and the question the
    three test questions never asked - can a user DO what the objective says? None for a workspace without a plan and files.
    """
    try:
        root = Path(workspace).resolve()
        goal = objective(root)
        files = [rel for rel in _files(root, _JS + _PY + (".html", ".htm", ".css")) if not _is_test(rel)]
        if not goal or not files:
            return None
        shown = []
        for rel in files[:14]:
            try:
                shown.append(f"{rel} ({(root / rel).stat().st_size:,} bytes)")
            except OSError:
                shown.append(rel)
        return (f"{PRODUCT_CHECK_TAG}: passing tests do not show that the product exists. The objective the user approved:\n"
                f"  \"{goal}\"\n"
                f"The program's files: {', '.join(shown)}" + (f", ... ({len(files) - 14} more)" if len(files) > 14 else "") + ".\n"
                "Before you report, go through the objective part by part: for EVERY thing it says a user can see or do, "
                "name the file that does it (look with file_system 'read' and its 'function' parameter - do not guess from "
                "file names). A part no file does is MISSING WORK, even when every task is finished: create a task for it "
                "(project_management add_task, naming the file to write and what it must do), request 'pm_manage' and "
                "assign it. Report the project as complete only when no part is missing.")
    except Exception as err:
        logger.debug(f"product_check: product_note failed: {err}")
        return None

# END OF FILE src/utils/product_check.py
