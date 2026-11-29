# START OF FILE src/utils/test_failure_routing.py
"""
The failures of a verification run go to the workers whose tests fail (Round 4e).

2026-10-29 11:08-13:06 (WiFi_Multiplayer_Snake_Game, qwen3.5:4b) "Kick-off Task 8: Run all tests and the game server to
verify the complete system works end-to-end" went to W2, the Technical Writer. The full pytest run had 30-40 failures and
60+ errors in FOUR test files, written by W1 and W3 for their own tasks. The task could not be finished before the whole
suite passed (Round 3e), and a "run the tests" task could change any file (Round 3o) - so W2 spent two hours editing other
workers' tests and src/websocket_server.py, was forced to report 9 times, and every time the watchdog sent it back to work;
PM1 told it "STOP trying file operations. Task 8 is about RUNNING TESTS" while the framework kept refusing the finish.

Now, when a task that only says to RUN / VERIFY the tests (it does not say to fix them) cannot be finished because the full
test run fails, the failing test files that ANOTHER worker made get a fix task for that worker ("Fix the failing tests in
tests/x.py: ..."), the verification task waits for those tasks (it is started again when they are finished), and its worker
is told to wait. A failing file the verification worker made itself, or whose owner is unknown, stays its own work. A file
gets at most MAX_FIX_ROUNDS such tasks per verification task; after that the verification worker handles it.
Only pytest output names the failing file per test (see src/utils/test_runs.failing_tests); other runners are not routed.
"""
import logging
import re
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

MAX_FIX_ROUNDS = 2
MAX_LISTED_TESTS = 3
FIX_TAG = "test_fix"
_FIX_WORD_RE = re.compile(r"\b(?:fix|fixes|fixing|fixed|repair|repairs|repairing|resolve|resolves|resolving|debug|debugs|"
                          r"correct|corrects|make\s+(?:\w+\s+){0,3}pass)\b", re.IGNORECASE)
_NAMED_TEST_FILE_RE = re.compile(r"\S+\.(?:m?js|cjs|ts|py)\b")


def verifies_tag(task_uuid: Any) -> str:
    return f"verifies:{str(task_uuid)[:8]}"


def says_to_fix(description: Optional[str]) -> bool:
    """True for a task text that says to fix / repair / resolve (failures, tests, bugs)."""
    from src.utils.task_files import strip_framework_notes  # Round 4g: the framework's notes are not the task
    return bool(description) and bool(_FIX_WORD_RE.search(strip_framework_notes(description)))


def is_verification_only_task(description: Optional[str]) -> bool:
    """A task that says to run / verify the WHOLE test suite and does not say to fix anything (nor names one test file).
    Round 4g: the command of a framework note ("run them with `node --test tests/*.test.js`") names no test file - with
    it, "Kick-off Task 10: Run pytest tests and start the server to verify ..." (2026-10-30) counted as a one-file task
    whose failures were not routed to their owners."""
    from src.utils.task_files import strip_framework_notes
    from src.utils.test_runs import is_test_run_task
    text = strip_framework_notes(description)
    return is_test_run_task(text) and not says_to_fix(text) and not _NAMED_TEST_FILE_RE.search(text)


def _names_score(text: str, rel: str) -> int:
    """How specifically a task text names the test file: 3 its path, 2 its name, 1 its folder ('tests/x/'), else 0."""
    lower, rel_lower = text.lower(), rel.lower()
    if rel_lower in lower:
        return 3
    if re.search(r"(?<![\w./-])" + re.escape(PurePosixPath(rel_lower).name) + r"(?![\w-])", lower):
        return 2
    folder = PurePosixPath(rel_lower).parent.as_posix()
    if folder not in ("", ".") and re.search(re.escape(folder) + r"/?(?![\w-])", lower):
        return 1
    return 0


def test_file_owner(tasks: List[Any], workspace: Any, rel: str, verification_uuid: str,
                    verifier: Optional[str], worker_ids: List[str]) -> Optional[Tuple[str, Any]]:
    """
    (worker id, task) that owns a test file: the worker that first changed it in this server run (with that task), else
    the worker of the task that names it most specifically (its path, its name, its folder; the earliest task first).
    Fix tasks of a routing count as the original's follow-up, not as owners. None if no other worker owns it.
    """
    from src.utils.task_utils import get_task_field
    from src.utils.file_authorship import first_change
    def worker_task(task: Any) -> bool:
        assignee = str(get_task_field(task, "assignee", "") or "").strip()
        tags = {str(tag) for tag in (get_task_field(task, "tags") or [])}
        return (assignee in worker_ids and str(get_task_field(task, "uuid", "")) != verification_uuid
                and FIX_TAG not in tags and "project_kickoff" not in tags)
    first = first_change(Path(workspace) / rel)
    if first and first.get("agent_id") in worker_ids:
        if first["agent_id"] == verifier:
            return None
        for task in tasks:
            if worker_task(task) and str(get_task_field(task, "uuid", "")).startswith(str(first.get("task_id") or "-")[:8]):
                return first["agent_id"], task
    scored = []
    for task in tasks:
        if not worker_task(task):
            continue
        score = _names_score(str(get_task_field(task, "description", "") or ""), rel)
        if score:
            entry = get_task_field(task, "entry", None)
            scored.append((-score, str(entry or ""), task))
    if not scored:
        return None
    _score, _entry, task = sorted(scored, key=lambda item: (item[0], item[1]))[0]
    owner = str(get_task_field(task, "assignee", "") or "").strip()
    return (owner, task) if owner != verifier else None


def fix_task_text(rel: str, items: List[str], verification_text: str) -> str:
    shown = "; ".join(items[:MAX_LISTED_TESTS]) + (f"; and {len(items) - MAX_LISTED_TESTS} more" if len(items) > MAX_LISTED_TESTS
                                                  else "")
    label = " ".join(str(verification_text).split())[:70]
    return (f"Fix the failing tests in {rel} ({len(items)} failing): {shown}. The full test run of '{label}' fails there. "
            f"Run `python -m pytest -q {rel}`, make each test call the code exactly as it is defined (read the code file "
            "first) and fix real bugs in the code; tell your PM about a bug in another worker's code.")


async def route_test_failures(tool: Any, tw: Any, project_name: str, session_name: str, task: Any, caller_id: Optional[str],
                              manager: Any) -> Optional[Dict[str, Any]]:
    """
    For a verification-only task whose full test run fails (the latest run of the current files): fix tasks for the other
    workers whose test files fail, the task made to wait for them - and the refusal that says so. None when nothing was
    routed (no such run, pytest gave no per-file summary, or every failing file is the verification worker's own).
    Never raises.
    """
    try:
        from src.utils.task_utils import get_task_field
        description = str(get_task_field(task, "description", "") or "")
        if not is_verification_only_task(description):
            return None
        from src.config.settings import settings
        from src.tools.sandbox_runner import resolve_shared_workspace
        from src.agents.tool_activity import workspace_fingerprint
        from src.utils.test_runs import FAILED, latest_test_run
        workspace = resolve_shared_workspace(settings.PROJECTS_BASE_DIR, str(project_name), str(session_name))
        run = latest_test_run(workspace)
        current = workspace_fingerprint(workspace)
        if not run or run.get("outcome") != FAILED or current is None or run.get("fingerprint") != current:
            return None
        failing: Dict[str, List[str]] = run.get("failing") or {}
        if not failing:
            return None
        from src.tools.project_management import _all_tasks
        from src.agents.constants import AGENT_TYPE_WORKER
        agents = getattr(manager, "agents", None) or {}
        worker_ids = [agent_id for agent_id, agent in agents.items() if getattr(agent, "agent_type", None) == AGENT_TYPE_WORKER]
        task_uuid = str(get_task_field(task, "uuid", ""))
        verifier = str(get_task_field(task, "assignee", "") or "").strip() or None
        all_tasks = [t for t in _all_tasks(tw) if str(get_task_field(t, "status", "") or "").strip().lower() != "deleted"]
        tag = verifies_tag(task_uuid)
        routed: List[Tuple[str, str, str, bool]] = []  # (file, owner, fix task uuid, new)
        aliases = tool._load_aliases(project_name, session_name)
        for rel, items in sorted(failing.items()):
            owner = test_file_owner(all_tasks, workspace, rel, task_uuid, verifier, worker_ids)
            if owner is None:
                continue
            owner_id, _owner_task = owner
            earlier = [t for t in all_tasks if tag in {str(x) for x in (get_task_field(t, "tags") or [])}
                       and rel in str(get_task_field(t, "description", "") or "")]
            still_open = [t for t in earlier if str(get_task_field(t, "status", "pending")).strip().lower() == "pending"]
            if still_open:
                routed.append((rel, owner_id, str(get_task_field(still_open[0], "uuid", "")), False))
                continue
            if len(earlier) >= MAX_FIX_ROUNDS:
                continue  # fixed twice and failing again: the verification worker's work now
            result = await tool._execute_add_task(tw, aliases, project_name, session_name, "framework", {
                "description": fix_task_text(rel, items, description), "project_filter": project_name,
                "assignee_agent_id": owner_id, "tags": f"{FIX_TAG},{tag}", "priority": "H"})
            if not isinstance(result, dict) or result.get("status") != "success" or not result.get("task_uuid"):
                logger.warning(f"test_failure_routing: the fix task for {rel} ({owner_id}) was not created: {result}")
                continue
            routed.append((rel, owner_id, str(result["task_uuid"]), not result.get("is_duplicate")))
        if not routed:
            return None
        fresh = tw.tasks.get(uuid=task_uuid)
        if fresh["depends"] is None:
            fresh["depends"] = set()
        for _rel, _owner, fix_uuid, _new in routed:
            fresh["depends"].add(tw.tasks.get(uuid=fix_uuid))
        fresh["task_progress"] = "waiting"
        fresh.save()
        lines = "\n".join(f"- {rel} -> {owner} (task {fix_uuid}{', new' if new else ''})" for rel, owner, fix_uuid, new in routed)
        mine = [rel for rel in failing if rel not in {r[0] for r in routed}]
        logger.warning(f"test_failure_routing: '{description[:60]}' - failures routed to their owners: "
                       f"{[(r[0], r[1]) for r in routed]}; left: {mine}.")
        message = (f"Task '{task_uuid}' was NOT marked finished: the full test run (`{run.get('command')}`) fails, and the "
                   f"failures are in test files OTHER workers made. The framework gave each its fix:\n{lines}\n"
                   "This task now WAITS for those tasks and is started again when they are finished - then run the whole "
                   "test suite once more and mark the task finished when it passes.")
        if mine:
            message += f" These failing files are yours to fix first: {', '.join(mine)}."
        else:
            message += (" Do NOT change their files: request 'worker_wait' now (a worker), or let the task wait (a PM).")
        return {"status": "error", "error_type": "tests_routed", "message": message,
                "routed": [{"file": rel, "assignee": owner, "task_uuid": fix_uuid} for rel, owner, fix_uuid, _ in routed]}
    except Exception as err:
        logger.warning(f"test_failure_routing: routing failed ({err}); not blocking more than before.")
        return None


# --- Round 4o: a test run that does not END because of another worker's class ------------------------------------------------
# 2026-10-31 09:53-10:48 "Kick-off Task 7: Write comprehensive automated tests ... in tests/" (W3) was refused 14 times with
# "its tests do not END": ScoreManager (src/score.js, W1) and Leaderboard (src/leaderboard.js, W2) start a setInterval in
# their constructors and keep no way to clear it. No test can stop such a timer, and W3 may not change those files - so the
# class's author gets a fix task, and the test task waits for it (as Round 4e does for failing test files).
def open_timer_fix_text(finding: Dict[str, Any], task_text: str) -> str:
    cls, module = finding["cls"], finding["module"]
    via = "" if finding["method"] == "constructor" else f", through `{finding['method']}()`"
    label = " ".join(str(task_text).split())[:70]
    return (f"Fix: `{cls}` in {module} starts a setInterval/setTimeout in its constructor (line {finding['line']}{via}) "
            f"and never clears it, so every test that makes a `{cls}` never ends ('{label}' waits for this). Keep the "
            f"timer's id (`this.timer = setInterval(...)`) and add a method that clears it (clearInterval), e.g. "
            f"`stop()` - or call `.unref()` on the timer. Change nothing else in what `{cls}` does.")


def hang_fix_text(rel: str, why: List[str], task_text: str, isolated: bool) -> str:
    """Round 5g: the fix task for the owner of a test file (or a module) that keeps another worker's test run from ENDING."""
    label = " ".join(str(task_text).split())[:70]
    shown = " ".join(str(why[0]).split())[:700] if why else ""
    return (f"Fix: `node --test` of {rel} never ENDS" + (" (run alone too)" if isolated else "")
            + f", so '{label}' cannot be finished (it waits for this)."
            + (f" The framework found: {shown}" if shown else " Something it starts (a timer, a server, a connection) is "
               "never stopped.")
            + " Make it end: start nothing when a file is loaded, keep every timer's id and stop it (or close the "
              "connection) in an after()/afterEach() hook. Change nothing else.")


def _hang_routes(workspace: Any, task_files: List[str], all_tasks: List[Any], task_uuid: str, worker: Optional[str],
                 worker_ids: List[str]) -> List[Tuple[str, str, str, List[str], bool]]:
    """
    Round 5g: (file, owner, kind, why, isolated) for the hanging test files of a task that ANOTHER worker made, and for the
    modules a test file of the task loads that start something when they are loaded and that another worker made. A test
    file counts as hanging when the framework ran it alone and it did not end (src/utils/test_task_check), or when its
    hint finds what keeps it open. Never raises.
    """
    routes: List[Tuple[str, str, str, List[str], bool]] = []
    try:
        from src.utils.code_map import _read, load_time_problems, open_timer_problems, project_loads
        from src.utils.test_task_check import last_hanging_files
        isolated = [rel for rel in last_hanging_files(workspace) if rel in task_files]
        seen = set()
        for rel in (isolated or task_files):
            why = open_timer_problems(workspace, rel)
            if not why and rel not in isolated:
                continue
            owner = test_file_owner(all_tasks, workspace, rel, task_uuid, worker, worker_ids)
            if owner is not None:
                if rel not in seen:
                    seen.add(rel)
                    routes.append((rel, owner[0], "test", why, rel in isolated))
                continue
            # the task worker's own test file: a module it loads that starts something on load, made by another worker
            source = _read(Path(workspace) / rel)
            for module in project_loads(Path(workspace), rel, source or ""):
                if module in seen:
                    continue
                loaded = load_time_problems(workspace, module, _read(Path(workspace) / module) or "", rel)
                if not loaded:
                    continue
                module_owner = test_file_owner(all_tasks, workspace, module, task_uuid, worker, worker_ids)
                if module_owner is not None:
                    seen.add(module)
                    routes.append((module, module_owner[0], "module", loaded, rel in isolated))
    except Exception as err:
        logger.debug(f"test_failure_routing: hang routes failed: {err}")
    return routes


async def route_open_timers(tool: Any, tw: Any, project_name: str, session_name: str, task: Any, caller_id: Optional[str],
                            manager: Any) -> Optional[Dict[str, Any]]:
    """
    For a task refused because its JavaScript tests do not END: fix tasks for the other workers whose classes start a timer
    in their constructor that no test can stop (src/utils/code_map.class_timer_findings), the task made to wait for them -
    and the refusal that says so. None when nothing was routed (no such class, or it is the task worker's own file).
    Round 5g: also a hanging test file another worker made (2026-11-16: tests/snake/snake.test.js, W2's, kept W1's Task 6
    from ending for 9.5 hours), and a module another worker made that starts something when it is loaded.
    Never raises.
    """
    try:
        from src.utils.task_utils import get_task_field
        from src.config.settings import settings
        from src.tools.sandbox_runner import resolve_shared_workspace
        from src.utils.file_authorship import files_changed_for_task
        from src.utils.test_task_check import JS_TEST_SUFFIXES, task_python_test_files
        from src.utils.code_map import class_timer_findings
        description = str(get_task_field(task, "description", "") or "")
        task_uuid = str(get_task_field(task, "uuid", ""))
        workspace = resolve_shared_workspace(settings.PROJECTS_BASE_DIR, str(project_name), str(session_name))
        changed = files_changed_for_task(task_uuid, workspace) if task_uuid else []
        task_files = task_python_test_files(workspace, description, changed, suffixes=JS_TEST_SUFFIXES)
        findings: Dict[str, Dict[str, Any]] = {}
        for rel in task_files:
            for finding in class_timer_findings(workspace, rel):
                if not finding.get("stoppers"):  # with a stopper the test itself can stop it
                    findings.setdefault(finding["module"], finding)
        from src.tools.project_management import _all_tasks
        from src.agents.constants import AGENT_TYPE_WORKER
        agents = getattr(manager, "agents", None) or {}
        worker_ids = [agent_id for agent_id, agent in agents.items() if getattr(agent, "agent_type", None) == AGENT_TYPE_WORKER]
        worker = str(get_task_field(task, "assignee", "") or "").strip() or None
        all_tasks = [t for t in _all_tasks(tw) if str(get_task_field(t, "status", "") or "").strip().lower() != "deleted"]
        # (file, owner, fix text, the line of the refusal)
        subjects: List[Tuple[str, str, str, str]] = []
        for module, finding in sorted(findings.items()):
            owner = test_file_owner(all_tasks, workspace, module, task_uuid, worker, worker_ids)
            if owner is None:
                continue  # the task worker's own file (the hint says what to change), or nobody's
            subjects.append((module, owner[0], open_timer_fix_text(finding, description),
                             f"- `{finding['cls']}` in {module} (line {finding['line']})"))
        class_files = {file for file, _o, _t, _l in subjects}
        for rel, owner_id, kind, why, isolated in _hang_routes(workspace, task_files, all_tasks, task_uuid, worker, worker_ids):
            if rel in class_files:
                continue
            what = "test file that never ends" if kind == "test" else "starts something when it is loaded"
            subjects.append((rel, owner_id, hang_fix_text(rel, why, description, isolated), f"- {rel} ({what})"))
        if not subjects:
            return None
        tag = verifies_tag(task_uuid)
        aliases = tool._load_aliases(project_name, session_name)
        routed: List[Tuple[str, str, str, bool, str]] = []  # (file, owner, fix task uuid, new, line)
        for subject, owner_id, text, line in subjects:
            earlier = [t for t in all_tasks if tag in {str(x) for x in (get_task_field(t, "tags") or [])}
                       and subject in str(get_task_field(t, "description", "") or "")]
            still_open = [t for t in earlier if str(get_task_field(t, "status", "pending")).strip().lower() == "pending"]
            if still_open:
                routed.append((subject, owner_id, str(get_task_field(still_open[0], "uuid", "")), False, line))
                continue
            if len(earlier) >= MAX_FIX_ROUNDS:
                continue
            result = await tool._execute_add_task(tw, aliases, project_name, session_name, "framework", {
                "description": text, "project_filter": project_name,
                "assignee_agent_id": owner_id, "tags": f"{FIX_TAG},{tag}", "priority": "H"})
            if not isinstance(result, dict) or result.get("status") != "success" or not result.get("task_uuid"):
                logger.warning(f"test_failure_routing: the hang fix task for {subject} ({owner_id}) was not created: {result}")
                continue
            routed.append((subject, owner_id, str(result["task_uuid"]), not result.get("is_duplicate"), line))
        if not routed:
            return None
        fresh = tw.tasks.get(uuid=task_uuid)
        if fresh["depends"] is None:
            fresh["depends"] = set()
        for _subject, _owner, fix_uuid, _new, _line in routed:
            fresh["depends"].add(tw.tasks.get(uuid=fix_uuid))
        fresh["task_progress"] = "waiting"
        fresh.save()
        lines = "\n".join(f"{line} -> {owner} (task {fix_uuid}{', new' if new else ''})"
                          for _subject, owner, fix_uuid, new, line in routed)
        logger.warning(f"test_failure_routing: '{description[:60]}' does not end - routed to their owners: "
                       f"{[(subject, owner) for subject, owner, _u, _n, _l in routed]}.")
        if all(subject in class_files for subject, _o, _u, _n, _l in routed):
            message = (f"Task '{task_uuid}' was NOT marked finished: its tests do not END, because classes in files OTHER "
                       "workers made start a setInterval/setTimeout in their constructor that nothing can clear - every test "
                       f"that makes one keeps Node running. The framework gave each its fix:\n{lines}\n"
                       "This task now WAITS for those tasks and is started again when they are finished - then call the new "
                       "method that clears the timer in an afterEach() hook of the tests, run them and mark the task "
                       "finished. Do NOT change their files: request 'worker_wait' now (a worker), or let the task wait (a PM).")
        else:
            message = (f"Task '{task_uuid}' was NOT marked finished: its tests do not END, and what keeps them running is in "
                       f"files OTHER workers made. The framework gave each its fix:\n{lines}\n"
                       "This task now WAITS for those tasks and is started again when they are finished - then run the tests "
                       "and mark the task finished. Do NOT change their files (or your own code to work around them): "
                       "request 'worker_wait' now (a worker), or let the task wait (a PM).")
        return {"status": "error", "error_type": "tests_routed", "message": message,
                "routed": [{"file": subject, "assignee": owner, "task_uuid": fix_uuid}
                           for subject, owner, fix_uuid, _n, _l in routed]}
    except Exception as err:
        logger.warning(f"test_failure_routing: timer routing failed ({err}); not blocking more than before.")
        return None

# --- Round 5l: the program of a verify task does not start -> the author of the file that stops it -----------------------
# 2026-11-19 13:47-14:24 (WiFi_Snake_Game) W2's "Run the tests and the program to verify that everything works" was refused
# four times: Werkzeug's production guard, a 404 for the page, the debug reloader after os.chdir, a port still held. W2 may
# not change W1's server/server.py, so every finding went W2 -> PM1 (in its own words) -> a new task -> W1 -> watchdog -> W2,
# about six minutes each. The framework now gives the exact finding to the file's author itself; the verify task waits.
MAX_RUN_FIX_ROUNDS = 4
RUN_FIX_TAG = "run_fix"


# Round 5s: a fix task that itself fails its program check. 2026-11-29 03:02-04:26 (WiFi_Snake_Multiplayer) PM1 moved the
# fix tasks for W1's src/server/server.js to W4 and W3 (W1 was busy); each refused finish of such a fix task routed a NEW fix
# task back to W1 with a new verifies:<fix task> tag - so MAX_RUN_FIX_ROUNDS never counted - and the title nested one level
# deeper each time ("Fix src/server/server.js: the program check of 'Fix src/server/server.js: the program check of
# 'Create missing ...'"). A fix task now keeps the root of its chain: its own file is its worker's to fix, other files are
# routed under the ROOT verify task's tag (and counted there), and the title names the root task.
_NESTED_RUN_FIX_RE = re.compile(r"^Fix [^:\n]+: the program check of '(.*)$", re.DOTALL)
_RUN_FIX_FILE_RE = re.compile(r"^Fix ([^:\s]+): the program check of '")


def root_verification_label(text: str) -> str:
    """Round 5s: the label of the task at the root of a fix-task chain ('Fix a: the program check of 'Fix a: the program
    check of 'Run all tests' failed ...' failed ...' -> 'Run all tests')."""
    label = " ".join(str(text or "").split())
    for _ in range(10):
        match = _NESTED_RUN_FIX_RE.match(label)
        if not match:
            break
        label = match.group(1)
    return label.split("' failed because of this file", 1)[0]


def run_fix_file(text: str) -> Optional[str]:
    """Round 5s: the file a run fix task is about ('Fix src/server/server.js: the program check of ...'), or None."""
    match = _RUN_FIX_FILE_RE.match(" ".join(str(text or "").split()))
    return match.group(1) if match else None


def run_fix_text(rel: str, problems: List[str], verification_text: str, command: str) -> str:
    label = root_verification_label(verification_text)[:100]
    shown = "\n".join(f"- {' '.join(str(p).split())[:700]}" for p in problems[:3])
    return (f"Fix {rel}: the program check of '{label}' failed because of this file:\n{shown}\n"
            f"Run `{command}` with command_executor (with ' &' at the end for a server: the result says 2.5 s later whether "
            "it still runs), fix what stops it, run it again until it keeps running (and its server sends the page), then "
            "mark this task finished.")


async def route_run_failures(tool: Any, tw: Any, project_name: str, session_name: str, task: Any, caller_id: Optional[str],
                             manager: Any, refusal: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    For a task that says to run the program, refused because the program does not start (or its page / scripts fail): a
    fix task for each OTHER worker whose file the problem is in ('run_problems' of the refusal, src/tools/
    project_management._program_run_refusal), the task made to wait for them - and the refusal that says so. None when
    nothing was routed (the task worker's own file, nobody's file, or MAX_RUN_FIX_ROUNDS fix tasks for that file already).
    Never raises.
    """
    try:
        from src.utils.task_utils import get_task_field
        from src.config.settings import settings
        from src.tools.sandbox_runner import resolve_shared_workspace
        from src.utils.program_run_check import is_program_run_task, server_entry
        description = str(get_task_field(task, "description", "") or "")
        if not is_program_run_task(description):
            return None  # the author's own task (Round 5l entry-file check): it fixes its file itself
        problems = refusal.get("run_problems") if isinstance(refusal, dict) else None
        if not problems:
            return None
        task_uuid = str(get_task_field(task, "uuid", ""))
        task_tags = {str(x) for x in (get_task_field(task, "tags") or [])}
        own_file = run_fix_file(description) if RUN_FIX_TAG in task_tags else None  # Round 5s: a fix task's own file
        root_tag = next((t for t in sorted(task_tags) if t.startswith("verifies:")), None) if own_file else None
        workspace = resolve_shared_workspace(settings.PROJECTS_BASE_DIR, str(project_name), str(session_name))
        entry = server_entry(workspace)
        command = entry[0] if entry else "the program's start command"
        from src.tools.project_management import _all_tasks
        from src.agents.constants import AGENT_TYPE_WORKER
        agents = getattr(manager, "agents", None) or {}
        worker_ids = [agent_id for agent_id, agent in agents.items() if getattr(agent, "agent_type", None) == AGENT_TYPE_WORKER]
        worker = str(get_task_field(task, "assignee", "") or "").strip() or None
        all_tasks = [t for t in _all_tasks(tw) if str(get_task_field(t, "status", "") or "").strip().lower() != "deleted"]
        by_file: Dict[str, List[str]] = {}
        for rel, text in problems:
            by_file.setdefault(str(rel), []).append(str(text))
        tag = root_tag or verifies_tag(task_uuid)  # Round 5s: a fix task routes under its chain's root
        aliases = tool._load_aliases(project_name, session_name)
        routed: List[Tuple[str, str, str, bool]] = []  # (file, owner, fix task uuid, new)
        kept: List[str] = []  # files of the task worker itself (or nobody's): they stay in the refusal
        for rel, items in by_file.items():
            if own_file and rel == own_file:
                kept.append(rel)  # Round 5s: the file this fix task is about is its worker's to fix - no fix task for it
                continue
            owner = test_file_owner(all_tasks, workspace, rel, task_uuid, worker, worker_ids)
            if owner is None:
                kept.append(rel)
                continue
            earlier = [t for t in all_tasks if tag in {str(x) for x in (get_task_field(t, "tags") or [])}
                       and RUN_FIX_TAG in {str(x) for x in (get_task_field(t, "tags") or [])}
                       and rel in str(get_task_field(t, "description", "") or "")]
            still_open = [t for t in earlier if str(get_task_field(t, "status", "pending")).strip().lower() == "pending"]
            if still_open:
                routed.append((rel, owner[0], str(get_task_field(still_open[0], "uuid", "")), False))
                continue
            if len(earlier) >= MAX_RUN_FIX_ROUNDS:
                kept.append(rel)
                continue
            result = await tool._execute_add_task(tw, aliases, project_name, session_name, "framework", {
                "description": run_fix_text(rel, items, description, command), "project_filter": project_name,
                "assignee_agent_id": owner[0], "tags": f"{FIX_TAG},{RUN_FIX_TAG},{tag}", "priority": "H"})
            if not isinstance(result, dict) or result.get("status") != "success" or not result.get("task_uuid"):
                logger.warning(f"test_failure_routing: the run fix task for {rel} ({owner[0]}) was not created: {result}")
                kept.append(rel)
                continue
            routed.append((rel, owner[0], str(result["task_uuid"]), not result.get("is_duplicate")))
        if not routed:
            return None
        fresh = tw.tasks.get(uuid=task_uuid)
        if fresh["depends"] is None:
            fresh["depends"] = set()
        for _rel, _owner, fix_uuid, _new in routed:
            fresh["depends"].add(tw.tasks.get(uuid=fix_uuid))
        fresh["task_progress"] = "waiting"
        fresh.save()
        lines = "\n".join(f"- {rel} -> {owner} (task {fix_uuid}{', new' if new else ''})" for rel, owner, fix_uuid, new in routed)
        logger.warning(f"test_failure_routing: the program of '{description[:60]}' does not run - routed to the authors: "
                       f"{[(rel, owner) for rel, owner, _u, _n in routed]}.")
        own = (f"\nThe problems in {', '.join(kept)} are YOURS to fix while you wait." if kept else "")
        await _tell_pm(manager, worker, routed, description)
        original = str(refusal.get("message") or "").split("\nPassing tests are not enough")[0]
        return {"status": "error", "error_type": "run_routed", "message": (
            f"{original}\nThe framework gave each problem to the author of its file:\n{lines}{own}\n"
            "This task now WAITS for those tasks and is started again when they are finished - then run the program again "
            "and mark the task finished. Do NOT change their files and do not ask your PM to relay the problem (it is told): "
            "request 'worker_wait' now (a worker), or let the task wait (a PM)."),
            "routed": [{"file": rel, "assignee": owner, "task_uuid": fix_uuid} for rel, owner, fix_uuid, _n in routed]}
    except Exception as err:
        logger.warning(f"test_failure_routing: run routing failed ({err}); not blocking more than before.")
        return None


async def _tell_pm(manager: Any, worker: Optional[str], routed: List[Tuple[str, str, str, bool]], description: str) -> None:
    """The PM of the project hears what was routed (it does not relay it). Never raises."""
    try:
        from src.agents.constants import AGENT_TYPE_PM
        agents = getattr(manager, "agents", None) or {}
        pm = next((agent for agent in agents.values() if getattr(agent, "agent_type", None) == AGENT_TYPE_PM), None)
        new = [(rel, owner, fix_uuid) for rel, owner, fix_uuid, is_new in routed if is_new]
        if pm is None or not new:
            return
        label = " ".join(str(description).split())[:100]
        text = ("[Framework Notification]: the program check of '" + label + f"' ({worker or 'its worker'}) failed; the "
                "framework gave each problem to the author of its file: "
                + "; ".join(f"{rel} -> {owner} (task {fix_uuid})" for rel, owner, fix_uuid in new)
                + ". Nothing to relay: the verify task waits for these tasks and is started again when they are finished.")
        pm.message_history.append({"role": "system", "content": text})
    except Exception as err:
        logger.debug(f"test_failure_routing: telling the PM failed: {err}")

# END OF FILE src/utils/test_failure_routing.py
