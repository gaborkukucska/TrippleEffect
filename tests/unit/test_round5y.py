# START OF FILE tests/unit/test_round5y.py
"""
Round 5y: a rung of the stuck-task ladder waits for the one before it.

2026-12-01 20:17-20:21 (WiFi_Snake_Multiplayer_Game, qwen3.5:4b) W2's "finished" was refused 6 times in 4 minutes for the
same missing package.json. PM1 was told at 20:17:49 and created the right task 27 s later; the Admin AI was told at
20:19:12 and the user at 20:21:21 anyway - before the PM's fix could be done (W2's task was finished at 20:27). The next
rung is now reached only at a strike ESCALATION_MIN_GAP_SECONDS (600) or more after the rung before.
"""
import types

import pytest

import src.agents  # noqa: F401 - resolves pre-existing circular import order


@pytest.fixture
def clock(monkeypatch):
    import src.agents.task_escalation as escalation
    now = {"t": 1000.0}
    monkeypatch.setattr(escalation, "_now", lambda: now["t"])
    return now


def test_the_run_of_2026_12_01_stops_at_the_pm(clock):
    from src.agents.task_escalation import ESCALATION_MIN_GAP_SECONDS, record_forced_report, record_refusal
    assert ESCALATION_MIN_GAP_SECONDS == 600.0
    agent = types.SimpleNamespace(agent_id="W2", active_task_id="e28a937e")
    problem = "src/auth.js requires the npm package 'uuid', but the project has NO package.json"
    seen = []
    for at in (0, 43):                                       # 20:14:38, 20:15:21 (the first one is new)
        clock["t"] = 1000.0 + at
        seen.append(record_refusal(agent, "e28a937e", problem))
    for at in (191, 252, 274):                               # 20:17:49 (PM), 20:18:50, 20:19:12 (was: the Admin AI)
        clock["t"] = 1000.0 + at
        seen.append(record_refusal(agent, "e28a937e", problem))
    clock["t"] = 1000.0 + 274
    seen.append(record_forced_report(agent))                 # 20:19:12, a forced report
    clock["t"] = 1000.0 + 403
    seen.append(record_refusal(agent, "e28a937e", problem))  # 20:21:21 (was: the user)
    assert seen == [None, None, ("e28a937e", 2, "pm"), None, None, None, None]


def test_the_next_rung_comes_at_the_first_strike_after_the_gap(clock):
    from src.agents.task_escalation import next_rung
    agent = types.SimpleNamespace(agent_id="W2")
    assert next_rung(agent, "t", 1) is None
    assert next_rung(agent, "t", 2) == "pm"
    clock["t"] += 599
    assert next_rung(agent, "t", 5) is None                  # still stuck, but the PM has had under 10 minutes
    clock["t"] += 1
    assert next_rung(agent, "t", 6) == "admin"               # skipped no rung: the Admin AI before the user
    clock["t"] += 600
    assert next_rung(agent, "t", 7) == "user"
    clock["t"] += 600
    assert next_rung(agent, "t", 12) is None                 # reminders: 6 more strikes ...
    assert next_rung(agent, "t", 13) == "user"               # ... and the gap
    clock["t"] += 100
    assert next_rung(agent, "t", 30) is None
    assert next_rung(agent, "other", 2) == "pm"              # every task has its own ladder


def test_a_new_problem_is_still_no_strike(clock):
    from src.agents.task_escalation import record_refusal
    agent = types.SimpleNamespace(agent_id="W1")
    assert [record_refusal(agent, "t", text) for text in ("a", "b", "c", "d")] == [None] * 4

# END OF FILE tests/unit/test_round5y.py
