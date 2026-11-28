# START OF FILE src/utils/host_sleep.py
"""
Round 5r: the framework sees, logs and tells the user when the computer it runs on was asleep.

2026-11-28 (WiFi_Multiplayer_Snake_Game, 15:36-22:01) the laptop slept twice: 15:47:42-16:09 (the log stops for 25 minutes,
then W2's Ollama stream is reported "stalled") and 20:19:53-22:00:10 (a 5 s retry wait lasted 100 minutes; the run
continued with DNS errors). Together 2 h 6 min of a 6 h 25 min run - and nothing in the log or the chat said that the
machine had been suspended: it looked like a framework hang (CURRENT_ISSUES #40).

A suspended process sees no time pass on the monotonic clock, while the wall clock (and Linux's CLOCK_BOOTTIME) keeps
counting. watch_host_sleep() compares the two every SLEEP_CHECK_SECONDS; a jump larger than SLEEP_REPORT_SECONDS is a
sleep: ONE warning in the log ("Host sleep detected: ...", which collect.py lists) and one "host_sleep" message in the main
chat. run.sh starts the framework under `systemd-inhibit` where it can (TE_INHIBIT_SLEEP=0 turns that off), so a run is
normally not suspended at all.

Never raises; stops with the task that runs it.
"""
import asyncio
import logging
import time
from typing import Any, Callable, Optional, Tuple

logger = logging.getLogger(__name__)

SLEEP_CHECK_SECONDS = 30.0
SLEEP_REPORT_SECONDS = 90.0
HOST_SLEEP_LOG_PREFIX = "Host sleep detected"


def _suspend_clock() -> Callable[[], float]:
    """A clock that keeps counting while the computer is suspended: CLOCK_BOOTTIME (Linux), else the wall clock."""
    boottime = getattr(time, "CLOCK_BOOTTIME", None)
    if boottime is not None:
        try:
            time.clock_gettime(boottime)
            return lambda: time.clock_gettime(boottime)
        except OSError:
            pass
    return time.time


def slept_seconds(before: Tuple[float, float], after: Tuple[float, float]) -> float:
    """How long the computer was suspended between two (suspend clock, monotonic clock) readings (0 if not at all)."""
    return max(0.0, (after[0] - before[0]) - (after[1] - before[1]))


def _clock(seconds: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(seconds))


def _duration(seconds: float) -> str:
    minutes = int(round(seconds / 60.0))
    if minutes < 60:
        return f"{max(minutes, 1)} min"
    return f"{minutes // 60} h {minutes % 60} min"


def sleep_notice(slept: float, woke_at: float) -> str:
    """The user's message for a sleep of `slept` seconds that ended at `woke_at` (wall clock)."""
    return (f"😴 This computer was asleep for about {_duration(slept)} ({_clock(woke_at - slept)} - {_clock(woke_at)}): "
            "the agents were frozen in that time, and model requests that were running may fail once and be retried. "
            "Nothing in the project is lost. To keep a long run awake, start it with ./run.sh (it asks the system not to "
            "sleep where systemd-inhibit is available) and leave the laptop's lid open.")


async def note_host_sleep(manager: Any, slept: float, woke_at: Optional[float] = None) -> bool:
    """Logs a detected sleep and tells the user in the main chat. Returns True if it was reported."""
    try:
        if slept < SLEEP_REPORT_SECONDS:
            return False
        woke_at = time.time() if woke_at is None else woke_at
        logger.warning(f"{HOST_SLEEP_LOG_PREFIX}: the computer was suspended for about {_duration(slept)} "
                       f"({_clock(woke_at - slept)} - {_clock(woke_at)}, {slept:.0f} s). The framework was frozen in that "
                       "time (no hang); requests that were in flight may fail now and are retried.")
        send = getattr(manager, "send_to_ui", None)
        if send is not None:
            await send({"type": "host_sleep", "agent_id": "system", "slept_seconds": round(slept),
                        "content": sleep_notice(slept, woke_at)})
        return True
    except Exception as err:
        logger.debug(f"note_host_sleep failed: {err}")
        return False


async def watch_host_sleep(manager: Any, check_seconds: float = SLEEP_CHECK_SECONDS,
                           clock: Optional[Callable[[], float]] = None,
                           monotonic: Callable[[], float] = time.monotonic) -> None:
    """Runs until cancelled: every check_seconds, a jump of the suspend clock against the monotonic clock is a sleep."""
    suspend_clock = clock or _suspend_clock()
    try:
        last = (suspend_clock(), monotonic())
        while True:
            await asyncio.sleep(check_seconds)
            now = (suspend_clock(), monotonic())
            slept = slept_seconds(last, now)
            last = now
            if slept >= SLEEP_REPORT_SECONDS:
                await note_host_sleep(manager, slept)
    except asyncio.CancelledError:
        raise
    except Exception as err:  # the watcher is a convenience: never take the framework down
        logger.debug(f"watch_host_sleep stopped: {err}")

# END OF FILE src/utils/host_sleep.py
