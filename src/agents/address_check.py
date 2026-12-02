# START OF FILE src/agents/address_check.py
"""
Round 6c: an address the Admin AI gives the user is checked before the user sees it.

2026-12-02 11:50:51 admin_ai ran `python -m src.server.server` without ' &'; after 30 s the framework stopped it ("timed
out ... its process group was terminated"), but its output said "Server running at http://0.0.0.0:9090/". At 11:51:27
admin_ai told the user "Laptop Snake Multiplayer is running! ... URL to test: http://localhost:9090" - nothing was running.
The user found nothing there four minutes later.

A message for the user (a reply or a send_message to the user) that gives an address of THIS computer (localhost,
127.x.x.x, 0.0.0.0, [::1]) with a port is checked: when nothing accepts a connection on that port, the message is not shown
and the Admin AI is told so (dead_address_note). The framework states the fact once per address and ADDRESS_NOTE_SECONDS -
a message sent again after that is shown as it is (e.g. one that says the program stopped).

Never raises: a failed check lets the message through.
"""
import asyncio
import logging
import re
import socket
import time
from typing import Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

ADDRESS_NOTE_SECONDS = 600.0
CONNECT_TIMEOUT_SECONDS = 1.0
WARNED_ATTR = "_dead_address_warned"
_LOCAL_URL_RE = re.compile(
    r"\bhttps?://(?P<host>localhost|127(?:\.\d{1,3}){3}|0\.0\.0\.0|\[::1\])(?::(?P<port>\d{2,5}))?(?P<path>/[^\s`'\"<>)\]]*)?",
    re.IGNORECASE)


def local_addresses(text: Any) -> List[Tuple[str, int]]:
    """(address as written, port) of every address of this computer with a port in `text`, in order, without repeats."""
    found: List[Tuple[str, int]] = []
    for match in _LOCAL_URL_RE.finditer(str(text or "")):
        port_text = match.group("port")
        if not port_text:
            continue
        port = int(port_text)
        if not 0 < port < 65536:
            continue
        address = match.group(0).rstrip(".,;:!?")
        if all(port != known for _, known in found):
            found.append((address, port))
    return found


def port_answers(port: int, timeout: float = CONNECT_TIMEOUT_SECONDS) -> bool:
    """True when a program accepts a connection on this computer's port."""
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


async def dead_address_note(agent: Any, text: Any) -> Optional[str]:
    """
    The note for the Admin AI when `text` gives an address of this computer on which nothing answers (the message is then
    not shown); None when every address answers, the text names none, or the agent was told about them a short while ago.
    """
    try:
        addresses = local_addresses(text)
        if not addresses:
            return None
        dead = []
        for address, port in addresses:
            if not await asyncio.to_thread(port_answers, port):
                dead.append((address, port))
        if not dead:
            return None
        warned = getattr(agent, WARNED_ATTR, None)
        if not isinstance(warned, dict):
            warned = {}
            setattr(agent, WARNED_ATTR, warned)
        now = time.time()
        key = ",".join(str(port) for _, port in dead)
        if now - float(warned.get(key, 0.0)) < ADDRESS_NOTE_SECONDS:
            return None  # told already: the agent decides
        warned[key] = now
        names = ", ".join(address for address, _ in dead)
        ports = ", ".join(str(port) for _, port in dead)
        logger.warning(f"address_check: '{getattr(agent, 'agent_id', '?')}' gave the user {names} - nothing answers on "
                       f"port(s) {ports}; the message was not shown.")
        return (f"[Framework Check]: Your message was NOT shown to the user. It gives the address {names}, but nothing "
                f"answers on port {ports} on this computer right now: the program is not running there. Check it (a server "
                "keeps running only when it was started in the background - the command ends with ' &'; read its log), "
                "then tell the user what is true. A message sent again as it is will be shown.")
    except Exception as err:
        logger.debug(f"address_check: the check failed, the message is shown: {err}")
        return None
