# START OF FILE tests/unit/test_round6g.py
"""
Round 6g (run of 2026-12-03 18:56-21:27 on Round 6f, WiFi_Snake_Game, Python 3.14, qwen3.5 via Ollama; the user: "seems to
be stuck"):

tests/test_game.py::TestGameServer::test_check_collisions_wall failed in every run from 20:00 on. The TEST is wrong: it sets
`player.position = (100, 100)`, adds the player and asserts a wall collision under the comment "At x=0" - the position was
never set back (with `player.position = (0, 10)` all 18 tests pass, server/server.py unchanged). W2 ("Fix the failing tests")
changed server/server.py check_collisions() instead, re-sending the same edit 14 times between 20:45 and 21:27. Round 3g's
"the same tests keep failing although files change" note (stuck_note) never spoke in 2.5 hours:
* the re-sent edits were caught as duplicates and changed no file - a run without a change in between does not count;
* the set of failing tests shrank as W2 fixed OTHER tests (4, 3, 2 ...) - the streak needs the same set;
* a run of unchanged files got the cached diagnosis.
Now each failing test is followed on its own, outside the cache (test_diagnosis.long_failing_note).
"""
import asyncio
import logging
from contextlib import contextmanager

import pytest

from src.utils import test_diagnosis
from src.utils.test_diagnosis import LONG_FAIL_RUNS, LONG_FAIL_SECONDS, long_failing_note, stuck_note

T = "tests/test_game.py::TestGameServer::"
WALL, MOVE, BOARD, FOOD = (T + "test_check_collisions_wall", T + "test_record_player_move", T + "test_get_leaderboard",
                           "tests/test_game.py::TestFoodSpawning::test_food_spawning_valid_position")
SERVER = "MAX_PLAYERS = 4\n\n\ndef check_collisions(player_id):\n    return False\n"
TESTS = "from server.server import check_collisions\n\n\ndef test_check_collisions_wall():\n    assert check_collisions('p')\n"


def _output(*failed):
    lines = [f"FAILED {name} - assert False is True" for name in failed]
    return "\n".join(lines + [f"{len(failed)} failed, {18 - len(failed)} passed in 0.10s"])


def _at(clock):
    hours, minutes, seconds = (int(part) for part in clock.split(":"))
    return 1796299200.0 + (hours - 20) * 3600 + minutes * 60 + seconds   # 2026-12-03 20:00:00 +08:00


@pytest.fixture
def ws(tmp_path):
    test_diagnosis.clear_cache()
    (tmp_path / "server").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "server" / "server.py").write_text(SERVER, encoding="utf-8")
    (tmp_path / "tests" / "test_game.py").write_text(TESTS, encoding="utf-8")
    yield tmp_path
    test_diagnosis.clear_cache()


def _edit(ws, rel, text):
    path = ws / rel
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


@contextmanager
def quiet():
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(logging.NOTSET)


# ============================================================================================ the run of 2026-12-03
def test_the_replay_of_w2s_runs_names_the_wrong_test(ws):
    """W2's runs: other tests fixed in between (the set shrinks), duplicate edits that change no file."""
    notes = []

    def run_tests(clock, *failed):
        output = _output(*failed)
        notes.append((clock, stuck_note(ws, output), long_failing_note(ws, output, now=_at(clock))))

    run_tests("20:07:52", MOVE, WALL, BOARD, FOOD)
    _edit(ws, "server/server.py", "# record_player_move\n")
    run_tests("20:25:07", WALL, BOARD, FOOD)
    _edit(ws, "server/server.py", "# get_leaderboard, add_player\n")
    run_tests("20:42:59", WALL, BOARD)
    _edit(ws, "server/server.py", "# check_collisions (693, 728, 765, 776 chars)\n")
    run_tests("20:46:22", WALL, BOARD)
    run_tests("20:58:23", WALL, BOARD)            # 20:53:24 the same edit again: DUPLICATE CAUGHT, no file changed
    run_tests("21:12:39", WALL, BOARD)            # 21:01-21:12 five more duplicates
    assert all(same_set is None for _clock, same_set, _long in notes)          # Round 3g's note: silent all along
    # 20:46:22, 40 minutes before the run ended: the 4th run since 20:07:52 in which the two failed, with changes between
    assert [clock for clock, _s, long in notes if long] == ["20:46:22"]
    note = notes[3][2]
    assert note.startswith(f"[Framework check - {WALL}, {BOARD} failed in EVERY one of the last 4 test runs, for 38 "
                           "minutes, although server/server.py changed in between:]\nOnly the code changed - the test "
                           "file(s) did not. So the TEST may be what is wrong.")
    assert "Do not bend the code to an impossible assertion" in note


def test_a_test_that_passes_starts_again_and_the_note_repeats_every_third_run(ws):
    def note(clock, *failed):
        return long_failing_note(ws, _output(*failed), now=_at(clock))
    assert note("20:00:00", WALL) is None
    for number, clock in enumerate(("20:10:00", "20:15:00"), 1):
        _edit(ws, "server/server.py", f"# {number}\n")
        assert note(clock, WALL) is None
    assert note("20:19:59", WALL) is None                                      # 4 runs, but under 20 minutes
    assert note("20:21:00", WALL).startswith(f"[Framework check - {WALL} failed in EVERY one of the last 5 test runs, "
                                             "for 21 minutes")
    assert note("20:22:00", WALL) is None and note("20:23:00", WALL) is None
    assert "the last 8 test runs" in note("20:24:00", WALL)                    # every 3rd run again
    assert note("20:25:00", BOARD) is None                                     # WALL passed: its count ends
    assert note("20:50:00", WALL) is None                                      # ... and starts again


def test_no_note_without_any_change_and_a_test_change_is_named(ws):
    for clock in ("20:00:00", "20:10:00", "20:20:00", "20:30:00"):
        assert long_failing_note(ws, _output(WALL), now=_at(clock)) is None   # only re-runs: nothing was tried
    _edit(ws, "tests/test_game.py", "# a test edit\n")
    note = long_failing_note(ws, _output(WALL), now=_at("20:40:00"))
    assert "although tests/test_game.py changed in between:]\nThese changes do not reach the cause." in note
    assert "If the assertion cannot be true, fix the assertion" in note
    assert long_failing_note(ws, "18 passed in 0.10s", now=_at("20:41:00")) is None


# ============================================================================================ outside the cache
def test_the_failed_run_diagnosis_counts_runs_the_cache_answers(ws, monkeypatch):
    from src.utils.test_diagnosis import diagnose_failed_test_run
    clock = {"now": _at("20:00:00")}
    monkeypatch.setattr(test_diagnosis.time, "time", lambda: clock["now"])

    async def no_isolation(*args, **kwargs):
        return None
    monkeypatch.setattr(test_diagnosis, "isolation_check", no_isolation)
    texts = []
    for minute in (0, 7, 14, 21, 28):                  # one real change, then runs of unchanged files (cached)
        clock["now"] = _at(f"20:{minute:02d}:00")
        if minute == 7:
            _edit(ws, "server/server.py", "# check_collisions\n")
        with quiet():
            texts.append(asyncio.run(diagnose_failed_test_run(ws, "python -m pytest -q", _output(WALL))))
    assert all("failed in EVERY one" not in text for text in texts[:3])
    assert f"[Framework check - {WALL} failed in EVERY one of the last 4 test runs, for 21 minutes" in texts[3]
    assert "failed in EVERY one" not in texts[4]                                # the cached text does not carry it


def test_the_same_set_note_is_not_repeated(ws):
    from src.utils.test_diagnosis import _with_long_note
    same_set = "\n\n[Framework check - the same 1 test(s) have failed in each of the last 4 runs, although x changed:]"
    assert _with_long_note(same_set, "[Framework check - t failed in EVERY one ...]") == same_set
    assert _with_long_note("", "[Framework check - t failed in EVERY one ...]") == "\n\n[Framework check - t failed in EVERY one ...]"
    assert _with_long_note("text", None) == "text"
    assert LONG_FAIL_RUNS == 4 and LONG_FAIL_SECONDS == 1200

# END OF FILE tests/unit/test_round6g.py
