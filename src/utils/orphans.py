# START OF FILE src/utils/orphans.py
"""
Round 5s: programs an agent started that outlived the framework run that started them ("orphans").

2026-11-28 19:06:50 (WiFi_Multiplayer_Snake_Game) W2 ran `node public/server/server.js &`. The framework shut down cleanly at
22:01 - and that server kept running: a command ending in ' &' runs in its own session (sandbox_runner, start_new_session),
and nothing stopped it. In the next run (2026-11-28 23:20 - 2026-11-29 07:31, WiFi_Snake_Multiplayer) it still held port
3000: from 23:25 on, the new project's server could not start ("EADDRINUSE"), the agents were refused `kill 48493`,
`fuser -k 3000/tcp` and `pkill -f ...` (rightly - it was not the project's process), were told "Port 3000 is held by
ANOTHER program ... make the project use a free port" (they never did), and PM1 made a task "Create missing server file:
public/server/server.js" from the leftover's command line - a second copy of the server, and a chain of fix tasks after it.

Every agent shell now carries the framework's identity (TE_FRAMEWORK_PID + TE_FRAMEWORK_STARTED, the /proc start time of the
framework process, so a reused pid is no owner). A process with TE_SANDBOX=1 is an ORPHAN when:
  - its TE_FRAMEWORK_PID is not running any more, or runs a different process (another start time) - and it is not this
    framework; or
  - it has no TE_FRAMEWORK_PID (started before Round 5s) and it started before this framework did.
A process whose framework still runs (another instance, a test run of the framework itself) is never touched.

Uses: the framework stops its own agents' process groups at shutdown (sandbox_runner.stop_started_groups), stops orphans at
startup (main.py), and frees a port an orphan holds before the run check starts the program and when a background start
ended with "address already in use" (free_port_from_orphan). Linux /proc only; elsewhere nothing is found. Never raises.
"""
import asyncio
import logging
import os
import signal
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

SANDBOX_MARKER = "TE_SANDBOX"
FRAMEWORK_PID_VAR = "TE_FRAMEWORK_PID"
FRAMEWORK_STARTED_VAR = "TE_FRAMEWORK_STARTED"
STOP_WAIT_SECONDS = 3.0


def start_ticks(pid: int) -> Optional[str]:
    """Field 22 of /proc/<pid>/stat (clock ticks after boot at which the process started), or None."""
    try:
        stat = Path(f"/proc/{int(pid)}/stat").read_text()
        return stat[stat.rfind(")") + 2:].split()[19]
    except Exception:
        return None


def running(pid: int) -> bool:
    """True while the process exists and is not a zombie (ended, not reaped yet: it holds no port and runs nothing)."""
    try:
        stat = Path(f"/proc/{int(pid)}/stat").read_text()
        return stat[stat.rfind(")") + 2:].split()[0] not in ("Z", "X")
    except Exception:
        return False


def framework_identity() -> Dict[str, str]:
    """The variables that tell an agent shell's processes which framework process started them."""
    return {FRAMEWORK_PID_VAR: str(os.getpid()), FRAMEWORK_STARTED_VAR: start_ticks(os.getpid()) or ""}


def _environ(pid: int) -> Dict[str, str]:
    try:
        raw = Path(f"/proc/{int(pid)}/environ").read_bytes()
    except OSError:
        return {}
    env: Dict[str, str] = {}
    for item in raw.split(b"\x00"):
        if b"=" in item:
            name, _, value = item.partition(b"=")
            env[name.decode(errors="replace")] = value.decode(errors="replace")
    return env


def _cmdline(pid: int) -> str:
    try:
        return Path(f"/proc/{int(pid)}/cmdline").read_bytes().replace(b"\x00", b" ").decode(errors="replace").strip()
    except OSError:
        return ""


def _cwd(pid: int) -> str:
    try:
        return os.readlink(f"/proc/{int(pid)}/cwd")
    except OSError:
        return ""


def _owner_alive(pid_text: str, started: str) -> bool:
    """True when the framework process named by the variables still runs (the same process: same start time)."""
    try:
        pid = int(pid_text)
    except (TypeError, ValueError):
        return False
    now = start_ticks(pid)
    return now is not None and (not started or now == started)


def is_orphan(env: Dict[str, str], pid: int, me: Optional[Dict[str, str]] = None) -> bool:
    """True for an agent-started process (TE_SANDBOX=1) whose framework run is over (see the module docstring)."""
    if env.get(SANDBOX_MARKER) != "1":
        return False
    me = me or framework_identity()
    owner, started = env.get(FRAMEWORK_PID_VAR), env.get(FRAMEWORK_STARTED_VAR, "")
    if owner:
        if owner == me[FRAMEWORK_PID_VAR] and (not started or started == me[FRAMEWORK_STARTED_VAR]):
            return False
        return not _owner_alive(owner, started)
    mine, its = me.get(FRAMEWORK_STARTED_VAR), start_ticks(pid)
    try:
        return bool(mine and its) and int(its) < int(mine)
    except ValueError:
        return False


def find_orphans(me: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """The orphans running now: [{pid, pgid, command, cwd}], at most one entry per process."""
    found: List[Dict[str, Any]] = []
    proc = Path("/proc")
    if not proc.is_dir():
        return found
    me = me or framework_identity()
    own_group = os.getpgrp()
    try:
        entries = list(proc.iterdir())
    except OSError:
        return found
    for entry in entries:
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == os.getpid():
            continue
        env = _environ(pid)
        if not env or not is_orphan(env, pid, me) or not running(pid):
            continue
        try:
            group = os.getpgid(pid)
        except OSError:
            continue
        if group == own_group:
            continue
        found.append({"pid": pid, "pgid": group, "command": _cmdline(pid), "cwd": _cwd(pid)})
    return found


def listening_pid(port: Optional[int]) -> Optional[int]:
    """The pid of ANY process listening on this TCP port (Linux /proc), or None."""
    try:
        if not port:
            return None
        proc = Path("/proc")
        inodes = set()
        for table in ("tcp", "tcp6"):
            try:
                lines = (proc / "net" / table).read_text().splitlines()[1:]
            except OSError:
                continue
            for line in lines:
                fields = line.split()
                if len(fields) > 9 and fields[3] == "0A" and int(fields[1].rsplit(":", 1)[1], 16) == int(port):
                    inodes.add(f"socket:[{fields[9]}]")
        if not inodes:
            return None
        for pid_dir in proc.iterdir():
            if not pid_dir.name.isdigit():
                continue
            try:
                for fd in (pid_dir / "fd").iterdir():
                    try:
                        if os.readlink(fd) in inodes:
                            return int(pid_dir.name)
                    except OSError:
                        continue
            except OSError:
                continue
        return None
    except Exception as err:
        logger.debug(f"listening_pid({port}) failed: {err}")
        return None


def _project_of(cwd: str) -> str:
    """'WiFi_Multiplayer_Snake_Game' for .../projects/WiFi_Multiplayer_Snake_Game/<session>/shared_workspace/..."""
    parts = Path(cwd or "").parts
    if "projects" in parts:
        rest = parts[parts.index("projects") + 1:]
        if rest:
            return rest[0]
    return ""


def describe(orphan: Dict[str, Any]) -> str:
    project = _project_of(orphan.get("cwd", ""))
    return (f"pid {orphan['pid']} `{str(orphan.get('command') or '?')[:120]}`"
            + (f" (project {project})" if project else ""))


async def _stop_group(group: int, pid: int) -> bool:
    """SIGTERM, then SIGKILL, to a process group (never the framework's own). True when it is gone."""
    if group == os.getpgrp() or pid == os.getpid():
        return False
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(group, sig)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
        waited = 0.0
        while waited < STOP_WAIT_SECONDS:
            if not running(pid):
                return True
            await asyncio.sleep(0.1)
            waited += 0.1
    return not running(pid)


async def stop_orphans(reason: str = "startup") -> List[str]:
    """Stops every orphan's process group; the descriptions of what was stopped. Never raises."""
    stopped: List[str] = []
    try:
        orphans = find_orphans()
        done_groups = set()
        for orphan in orphans:
            if orphan["pgid"] in done_groups:
                continue
            done_groups.add(orphan["pgid"])
            if await _stop_group(orphan["pgid"], orphan["pid"]):
                text = describe(orphan)
                stopped.append(text)
                logger.warning(f"Orphan stopped ({reason}): {text} - a program an agent started in an earlier run of "
                               "TrippleEffect, still running after that run ended.")
    except Exception as err:
        logger.warning(f"stop_orphans failed ({err}); nothing more stopped.")
    return stopped


async def free_port_from_orphan(port: Optional[int]) -> Optional[str]:
    """When an orphan holds this port: stops it and returns the sentence that says so; else None. Never raises."""
    try:
        pid = listening_pid(port)
        if not pid or not is_orphan(_environ(pid), pid):
            return None
        orphan = {"pid": pid, "pgid": os.getpgid(pid), "command": _cmdline(pid), "cwd": _cwd(pid)}
        if not await _stop_group(orphan["pgid"], pid):
            return None
        text = describe(orphan)
        logger.warning(f"Orphan stopped (it held port {port}): {text}.")
        return (f"port {port} was held by a program an agent had started in an EARLIER run of TrippleEffect ({text}), "
                "still running after that run ended; the framework stopped it - the port is free now")
    except Exception as err:
        logger.debug(f"free_port_from_orphan({port}) failed: {err}")
        return None

# END OF FILE src/utils/orphans.py
